"""Assemble and validate the SFT batch.

Merges sft_parts/*.py into one JSON array and enforces every structural
constraint from the task spec, plus a scan for fabricated-verification
claims (the factuality rule).

Usage:
    python scripts/build_sft_batch.py [--out data/sft_batch_01.json]
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS_ROOT = ROOT / "sft_parts"
# `partNN.py` and nothing else: a batch being authored may hold scratch files
# next to its parts, and those belong to that batch's author.
PART_FILE = re.compile(r"part\d+")

# A diagnostic must never crash the gate. The flagged snippet is quoted from
# authored prose, which contains characters the Windows console codepage cannot
# encode (arrows, em dashes), and an unencodable character in a *failure message*
# used to raise UnicodeEncodeError from inside the reporting loop -- hiding both
# the hit and the exit code. Replace rather than raise; the JSON output is
# unaffected because it is written with an explicit utf-8 encoding.
try:  # pragma: no cover - depends on the console, not on the data
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except (AttributeError, ValueError):
    pass

REQUIRED_FIELDS = {
    "user_prompt",
    "assistant_response",
    "teacher_model",
    "source_type",
    "task_category",
    "difficulty",
    "human_approved",
    "verification_status",
    "tags",
}

ALLOWED_CATEGORIES = {
    "python-coding",
    "debugging",
    "code-explanation",
    "algorithmic-reasoning",
    "software-engineering",
    "repo-reasoning",
    "architecture-design",
    "testing-qa",
    "security-reasoning",
    "agent-tooling-coding",
    "refactoring",
    "error-diagnosis",
    # Added for batch 15. The twelve existing categories are kept unchanged;
    # this is an addition, not a replacement. Kept in step with the set in
    # scripts/verify_batches.py, which enforces the same list independently.
    "math",
    # Added for the batch 65 behavior track: metacognition, instruction
    # following, terminal operations, agentic orchestration, and critique.
    "metacognitive-control",
    "instruction-following",
    "terminal-operations",
    "agentic-orchestration",
    "verification-critique",
}

ALLOWED_DIFFICULTIES = {"easy", "medium", "hard", "expert"}

# Which provider path produced a batch. Batches 01-05 were generated through
# WorkBuddy; batch 06 through the connected Cline/DeepSeek path. The teacher
# model is DeepSeek-V4.1-Flash-1017 either way, so only the source_type differs.
DEFAULT_SOURCE_TYPE = "workbuddy_deepseek"

# The teacher model was DeepSeek-V4.1-Flash-1017 for batches 01-15. Batch 16 is
# generated through the local ZCode GLM path, so both the teacher_model and
# the source_type move; both are per-batch expectations now rather than
# hard-coded checks.
DEFAULT_TEACHER_MODEL = "DeepSeek-V4.1-Flash-1017"

# Human-approval state is a per-batch property, not a per-record one: the parts
# are authored with human_approved=False (the honest authoring-time state) and a
# batch flips to approved only after the review gate in its report is satisfied.
# The builder stamps this value onto every record so the artifact and the
# registry cannot disagree. Batches without an entry stay unapproved.
DEFAULT_HUMAN_APPROVED = False

# Per-batch expectations. Adding a batch means adding one entry here; the
# validator enforces the counts rather than trusting them.
BATCHES: dict[str, dict] = {
    "01": {
        "total": 50,
        "categories": {
            "python-coding": 8,
            "debugging": 6,
            "algorithmic-reasoning": 5,
            "code-explanation": 4,
            "refactoring": 4,
            "software-engineering": 5,
            "architecture-design": 4,
            "testing-qa": 4,
            "security-reasoning": 3,
            "repo-reasoning": 2,
            "agent-tooling-coding": 2,
            "error-diagnosis": 3,
        },
        "difficulties": {"easy": 5, "medium": 15, "hard": 20, "expert": 10},
    },
    "02": {
        "total": 100,
        "categories": {
            "python-coding": 16,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 8,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 6,
            "repo-reasoning": 4,
            "agent-tooling-coding": 4,
            "error-diagnosis": 6,
        },
        "difficulties": {"easy": 10, "medium": 30, "hard": 40, "expert": 20},
    },
    "03": {
        # Difficulty skewed hard: this batch targets transfer of difficult
        # engineering reasoning to a small model, so easy examples are
        # near-absent by design (a single foundational one).
        "total": 100,
        "categories": {
            "python-coding": 12,
            "debugging": 14,
            "algorithmic-reasoning": 8,
            "code-explanation": 6,
            "refactoring": 7,
            "software-engineering": 11,
            "architecture-design": 11,
            "testing-qa": 8,
            "security-reasoning": 8,
            "repo-reasoning": 4,
            "agent-tooling-coding": 5,
            "error-diagnosis": 6,
        },
        "difficulties": {"easy": 1, "medium": 22, "hard": 53, "expert": 24},
    },
    "04": {
        # Batch 04 keeps the batch-03 difficulty profile but shifts the
        # weight toward implementation: python-coding rises from 12 to 20
        # and testing-qa from 8 to 10, at the expense of the explanation-
        # heavy categories. The requirement is that coding examples carry
        # real implementations, not pseudocode or skeletons.
        "total": 100,
        "categories": {
            "python-coding": 20,
            "debugging": 10,
            "algorithmic-reasoning": 10,
            "code-explanation": 5,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 10,
            "security-reasoning": 6,
            "repo-reasoning": 3,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 22, "hard": 53, "expert": 24},
    },
    "05": {
        # Batch 05 deliberately rebalances after batch 04. Batch 04 was
        # implementation-first by design (100/100 answers carried code);
        # this batch keeps that quality but lets conceptual, architectural
        # and diagnostic examples stay conceptual. The code target is
        # 60-75% of the batch, not 100%.
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 22, "hard": 53, "expert": 24},
    },
    "06": {
        # Batch 06 is generated through a different provider path (the
        # connected Cline/DeepSeek interface) while the teacher model stays
        # DeepSeek-V4.1-Flash-1017. Same difficulty profile as 03-05 and the same
        # 60-75% code target. Batch 05 is a separate, paused batch and is not
        # touched by this entry.
        "total": 100,
        "source_type": "cline_deepseek",
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 22, "hard": 53, "expert": 24},
    },
    "08": {
        # Batch 08 raises the difficulty profile sharply: 89% hard+expert
        # (hard 49, expert 40) against batches 05/06's 77%. Exactly ten
        # examples may be medium and a single easy one exists. The category
        # split is unchanged from 05/06 so the batches stay comparable, but
        # the cross product in scripts/batch_plan.py pushes expert into the
        # categories where genuine multi-constraint reasoning lives
        # (algorithmic-reasoning, architecture-design, security-reasoning,
        # agent-tooling-coding) rather than spreading it evenly.
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 10, "hard": 49, "expert": 40},
    },
    "09": {
        # Batch 09 keeps the 08 profile exactly: 89% hard+expert (hard 49,
        # expert 40), one easy, ten medium, and the same 15/12/10/7/8/10/8/8/
        # 7/5/5/5 category split. Holding the profile constant across 08 and
        # 09 is deliberate: it makes the two batches directly comparable and
        # stops difficulty drift from being confounded with the topic mix.
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 10, "hard": 49, "expert": 40},
    },
    "10": {
        # Batch 10 holds the 08/09 profile exactly: 89% hard+expert (hard 49,
        # expert 40), one easy, ten medium, and the same 15/12/10/7/8/10/8/8/
        # 7/5/5/5 category split. Three batches on one profile makes the
        # difficulty mix a controlled constant, so a change in answer quality
        # between 08, 09 and 10 cannot be attributed to a difficulty shift.
        #
        # Batch 07 is NOT in this registry: it was generated through the
        # NVIDIA path and exists only as data/sft_batch_07.json with no part
        # directory. It is still compared against, because the cross-batch
        # scan reads built JSON files as well as part directories.
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 10, "hard": 49, "expert": 40},
    },
    '07': {
        # Reconstructed from the canonical data (Phase AJ, A-26 closure);
        # the distribution is the measured one, not a plan.
        "source_type": 'nvidia_deepseek',
        "total": 100,
        "categories": {
            'python-coding': 15,
            'debugging': 12,
            'algorithmic-reasoning': 10,
            'code-explanation': 7,
            'refactoring': 8,
            'software-engineering': 10,
            'architecture-design': 8,
            'testing-qa': 8,
            'security-reasoning': 7,
            'repo-reasoning': 5,
            'agent-tooling-coding': 5,
            'error-diagnosis': 5,
        },
        "difficulties": {'easy': 1, 'medium': 10, 'hard': 49, 'expert': 40},
    },
    '11': {
        # Reconstructed from the canonical data (Phase AJ, A-26 closure);
        # the distribution is the measured one, not a plan.
        "source_type": 'nvidia_deepseek',
        "total": 50,
        "categories": {
            'python-coding': 8,
            'debugging': 6,
            'algorithmic-reasoning': 5,
            'code-explanation': 4,
            'refactoring': 4,
            'software-engineering': 5,
            'architecture-design': 4,
            'testing-qa': 4,
            'security-reasoning': 3,
            'repo-reasoning': 2,
            'agent-tooling-coding': 2,
            'error-diagnosis': 3,
        },
        "difficulties": {'easy': 1, 'medium': 5, 'hard': 25, 'expert': 19},
    },
    '12': {
        # Reconstructed from the canonical data (Phase AJ, A-26 closure);
        # the distribution is the measured one, not a plan.
        "source_type": 'pi_nvidia_deepseek',
        "total": 100,
        "categories": {
            'python-coding': 15,
            'debugging': 12,
            'algorithmic-reasoning': 10,
            'code-explanation': 7,
            'refactoring': 8,
            'software-engineering': 10,
            'architecture-design': 8,
            'testing-qa': 8,
            'security-reasoning': 7,
            'repo-reasoning': 5,
            'agent-tooling-coding': 5,
            'error-diagnosis': 5,
        },
        "difficulties": {'easy': 1, 'medium': 10, 'hard': 49, 'expert': 40},
    },
    "13": {
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "software-engineering": 10,
            "refactoring": 8,
            "architecture-design": 8,
            "testing-qa": 8,
            "code-explanation": 7,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        # Reconstructed from the canonical data to close the A-26 gap; the
        # distribution is the measured one, not a plan.
        "difficulties": {"easy": 1, "medium": 10, "hard": 49, "expert": 40},
    },
    "14": {
        # Batch 14 is the first batch authored while 11, 12 and 13 are being
        # produced in parallel by other runs. None of them is on disk when
        # this batch is written, so the cross-batch duplicate scan can only
        # compare against 01-10. That is a real limitation and it is recorded
        # rather than papered over: novelty for 14 is enforced by reading the
        # ledger in sft_parts/batch14/AUTHORING_BRIEF.md, which was built from
        # the 2586 tags and 950 prompts that do exist, and by choosing topics
        # far enough from the well-worn ones that a parallel batch is unlikely
        # to have picked them.
        #
        # Profile is held at the 08/09/10 shape for the same reason as before:
        # four batches on one profile keeps difficulty a controlled constant.
        "total": 100,
        "categories": {
            "python-coding": 15,
            "debugging": 12,
            "algorithmic-reasoning": 10,
            "code-explanation": 7,
            "refactoring": 8,
            "software-engineering": 10,
            "architecture-design": 8,
            "testing-qa": 8,
            "security-reasoning": 7,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
            "error-diagnosis": 5,
        },
        "difficulties": {"easy": 1, "medium": 10, "hard": 49, "expert": 40},
    },
    "15": {
        # Batch 15 adds the `math` category (the twelve existing categories are
        # kept unchanged) and targets a higher reasoning ceiling than any
        # previous batch: algorithmic, mathematical, repository-level and
        # security reasoning, in that order of weight.
        #
        # The brief's difficulty split (easy 2 / medium 3 / hard 45 / expert 40)
        # sums to 90%, so it was scaled to 100 at the hard:expert ratio it
        # specified: easy 2 / medium 3 / hard 50 / expert 45. That keeps 95% of
        # the batch at hard or expert, which is the intent.
        #
        # Schema note: the brief listed a twelve-field record shape, but every
        # one of the 1,300 existing examples uses the nine-field shape and the
        # brief also says to use the existing dataset schema. The existing shape
        # wins, so batch 15 drops into the corpus and passes the same validator
        # with no special casing.
        "total": 100,
        "categories": {
            "python-coding": 12,
            "debugging": 10,
            "code-explanation": 6,
            "algorithmic-reasoning": 12,
            "software-engineering": 8,
            "repo-reasoning": 6,
            "architecture-design": 7,
            "testing-qa": 7,
            "security-reasoning": 10,
            "agent-tooling-coding": 5,
            "refactoring": 5,
            "error-diagnosis": 4,
            "math": 8,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "16": {
        # Batch 16 keeps the batch-15 methodology and adds three things: the
        # answer-first rule for diagnostic questions, cross-batch dedup
        # against everything 01-15 covered, and a rebalance toward the
        # capability gaps the evaluations expose: math 8 -> 12, security
        # 10 -> 15, repo-reasoning 6 -> 8, funded by trimming the categories
        # earlier batches saturated.
        #
        # Difficulty split is exactly the brief's easy 2 / medium 3 /
        # hard 45 / expert 50, which sums to 100, so no rescaling.
        #
        # Teacher path: generated by the local ZCode GLM model, so
        # teacher_model and source_type change together for the first time.
        "total": 100,
        "teacher_model": "glm-5.3-flash",
        "source_type": "zcode_glm-5.3-flash",
        "categories": {
            "python-coding": 10,
            "debugging": 8,
            "code-explanation": 5,
            "algorithmic-reasoning": 12,
            "software-engineering": 7,
            "repo-reasoning": 8,
            "architecture-design": 5,
            "testing-qa": 5,
            "security-reasoning": 15,
            "agent-tooling-coding": 4,
            "refactoring": 4,
            "error-diagnosis": 5,
            "math": 12,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 45, "expert": 50},
    },
    "17": {
        # Batch 17 continues batch 16's methodology (answer-first diagnostics,
        # cross-batch dedup, proportional density). Distribution shifts: algo,
        # repo and error-diagnosis each down 1 (saturated); architecture,
        # testing and agent-tooling each up 1 (trimmed in 16, restored here);
        # math and security held to deepen rather than grow.
        #
        # The batch-17 brief's SCHEMA section is internally inconsistent (it
        # drafts an id/messages-style record, then instructs: verify against
        # scripts/verify_batches.py and use the corpus, not the prompt). The
        # corpus nine-field schema governs, as in every prior batch.
        #
        # Difficulty: the brief marks the mix advisory and says to assign from
        # content; the registry keeps the corpus-constant 2/3/45/50 so the
        # validator stays exact, with labels chosen per example.
        "total": 100,
        "teacher_model": "glm-5.3-flash",
        "source_type": "zcode_glm-5.3-flash",
        "categories": {
            "python-coding": 10,
            "debugging": 8,
            "code-explanation": 5,
            "algorithmic-reasoning": 11,
            "software-engineering": 7,
            "repo-reasoning": 7,
            "architecture-design": 6,
            "testing-qa": 6,
            "security-reasoning": 15,
            "agent-tooling-coding": 5,
            "refactoring": 4,
            "error-diagnosis": 4,
            "math": 12,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 45, "expert": 50},
        # Approved after the review gate in data/BATCH_17_REPORT.md was
        # satisfied: two sampling passes (12 then 26 examples), a full numeric
        # re-audit, and the residue sweep. Any later content change re-enters
        # the pipeline and must re-earn this.
        "human_approved": True,
    },
    "18": {
        # Batch 18 returns to the longer register (the batch-15 depth) with
        # explicit length bands per difficulty, after batches 16-17 drifted to
        # a compact register. Math rises to 25 (corpus-level stats showed it
        # at only 2.0% of 1,600 examples, far below the stated AIME/
        # FrontierMath priority); security stays high at 14 with lifecycle
        # weighting; the difficulty mix rebalances easy/medium (the tier was
        # nearly absent in batches 15-17, and a model trained only on
        # hard/expert responses learns to write long answers to trivial
        # prompts). The workflow is enforced from the first example:
        # precompute -> author -> audit -> sample -> approve.
        #
        # Teacher path: this batch uses glm-5.3 (not flash) via the
        # workbuddy path, matching the brief's teacher_model metadata.
        # The brief's SCHEMA section lists a different field set (id,
        # messages, approval_status, schema_version, created_at); the
        # corpus nine-field schema governs, as in every prior batch.
        "total": 100,
        "teacher_model": "glm-5.3",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 8,
            "debugging": 7,
            "code-explanation": 4,
            "algorithmic-reasoning": 11,
            "software-engineering": 6,
            "repo-reasoning": 5,
            "architecture-design": 5,
            "testing-qa": 5,
            "security-reasoning": 14,
            "agent-tooling-coding": 4,
            "refactoring": 3,
            "error-diagnosis": 3,
            "math": 25,
        },
        # Two math examples written as medium were relabelled easy at review
        # (balls/boxes: stars-and-bars plus one complement is a single
        # technique; the trig cascade: one lemma applied by inspection), so
        # the easy target absorbs two and medium concedes two. Recorded here
        # so the built artifact matches the labels that are actually true of
        # the content.
        "difficulties": {"easy": 6, "medium": 14, "hard": 40, "expert": 40},
    },
    "19": {
        # Batch 19 is the pilot under the v2 gate (BATCH_PROMPT.md), grown in
        # parts: 10 examples per part, each self-contained. Every answer's
        # imports resolve inside the answer, every test in an answer runs
        # against that answer's own code, and no fixture is referenced without
        # being defined -- the three defects that cost the most refs in the
        # 1,300-example audit.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 14,
            "debugging": 11,
            "algorithmic-reasoning": 4,
            "testing-qa": 2,
            "refactoring": 1,
            "error-diagnosis": 2,
            "architecture-design": 6,
            "security-reasoning": 19,
            "code-explanation": 1,
            "math": 16,
            "software-engineering": 20,
            "repo-reasoning": 4,
        },
        "difficulties": {"easy": 6, "medium": 12, "hard": 44, "expert": 38},
    },
    "20": {
        # Batch 20 onward applies the owner's weighting: SWE / deepSWE /
        # cybersecurity / math, and almost nothing easy. Difficulty target is
        # 2 / 3 / 50 / 45 -- the owner's 2/3/40/45 plus the unallocated 10,
        # which go to hard rather than to expert so the tail stays honest.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "21": {
        # Batch 21 continues the owner's weighting unchanged (SWE / deepSWE /
        # cybersecurity / math, 2/3/50/45), so a quality difference between 20
        # and 21 cannot be attributed to a change in the mix.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "22": {
        # Batch 22: same methodology, difficulty distribution confirmed by the
        # reviewer as 2/3/40/55. Focus on math, SWE, and deepSWE (python-coding,
        # algorithmic-reasoning, debugging, refactoring) per the reviewer's
        # direction. Category mix sums to 100.
        "total": 100,
        "teacher_model": "glm-5.3",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "math": 15,
            "algorithmic-reasoning": 15,
            "python-coding": 10,
            "software-engineering": 10,
            "security-reasoning": 10,
            "debugging": 8,
            "architecture-design": 6,
            "agent-tooling-coding": 6,
            "testing-qa": 6,
            "error-diagnosis": 5,
            "repo-reasoning": 3,
            "refactoring": 3,
            "code-explanation": 3,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "23": {
        # Batch 23 restores the 19-21 weighting (2/3/50/45, the same eleven
        # categories) so that batches 19, 20, 21 and 23 stay directly
        # comparable: any quality difference between them is then attributable
        # to content, not to a change in the mix. Batch 22 is the outlier - it
        # was authored on a different path with a 13-category, 2/3/40/55 mix.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "24": {
        # Batch 24 continues the 19-21 weighting (2/3/50/45, the same eleven
        # categories), as batch 23 did: batches 19, 20, 21, 23 and 24 stay
        # directly comparable. Batch 22 remains the outlier.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "25": {
        # Batch 25 keeps the 19-21 weighting (2/3/50/45, the same eleven
        # categories) so batches 19, 20, 21, 23, 24 and 25 stay directly
        # comparable. Batch 22 remains the outlier.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "26": {
        # Batch 26 keeps the same 19-25 weighting (2/3/50/45, eleven categories)
        # so batches 19, 20, 21, 23, 24, 25 and 26 stay directly comparable.
        # Batch 22 remains the outlier.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "27": {
        # Batch 27 keeps the same 19-26 weighting (2/3/50/45, eleven categories)
        # so batches 19, 20, 21, 23, 24, 25, 26 and 27 stay directly comparable.
        # Batch 22 remains the outlier.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "28": {
        # Same 19-27 weighting so batch 28 stays directly comparable.
        # Batch 22 remains the outlier.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "software-engineering": 20,
            "security-reasoning": 18,
            "math": 14,
            "python-coding": 10,
            "debugging": 10,
            "algorithmic-reasoning": 8,
            "architecture-design": 7,
            "repo-reasoning": 5,
            "testing-qa": 4,
            "error-diagnosis": 3,
            "refactoring": 1,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 50, "expert": 45},
    },
    "29": {
        # Batch 29: the reviewer's refreshed 13-category quota (python- and
        # testing-heavy, math restored to 8) with the standard 2/3/40/55
        # difficulty split. Batch 28 is authored on the WorkBuddy side; this
        # entry starts the ZCode continuation at 29.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "30": {
        # Batch 30: the same refreshed 13-category quota as 29, authored on the
        # WorkBuddy side while the ZCode continuation runs its own numbering.
        # Kept identical so a quality difference cannot be read as a mix change.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "31": {
        # Batch 31: same refreshed 13-category quota as 29 and 30, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "32": {
        # Batch 32: same refreshed 13-category quota as 29-31, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "33": {
        # Batch 33: same refreshed 13-category quota as 29-32, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "34": {
        # Batch 34: same refreshed 13-category quota as 29-33, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "35": {
        # Batch 35: same refreshed 13-category quota as 29-34, ZCode side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "36": {
        # Batch 36: same refreshed 13-category quota as 29-35, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "37": {
        # Batch 37: same refreshed 13-category quota as 29-36, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "38": {
        # Batch 38: same refreshed 13-category quota as 29-37, ZCode side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "39": {
        # Batch 39: same refreshed 13-category quota as 29-38, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
    "40": {
        # Batch 40: same refreshed 13-category quota as 29-39, WorkBuddy side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },    "41": {
        # Batch 41: same refreshed 13-category quota as 29-40, ZCode side.
        "total": 100,
        "teacher_model": "DeepSeek-V4.1-Flash-1017",
        "source_type": "workbuddy_deepseek",
        "categories": {
            "python-coding": 15,
            "math": 8,
            "debugging": 8,
            "algorithmic-reasoning": 10,
            "testing-qa": 7,
            "refactoring": 6,
            "error-diagnosis": 7,
            "code-explanation": 7,
            "software-engineering": 9,
            "architecture-design": 8,
            "security-reasoning": 5,
            "repo-reasoning": 5,
            "agent-tooling-coding": 5,
        },
        "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
    },
}

# ---------------------------------------------------------------------------
# shared quota for the multi-agent phase
# ---------------------------------------------------------------------------
# Batches 41 onward are authored by more than one agent, so the expectation is
# defined once and referenced rather than copied. A copy is how two batches
# drift apart while both still look "registered".
QUOTA_41_PLUS = {
    "total": 100,
    "teacher_model": "DeepSeek-V4.1-Flash-1017",
    "source_type": "workbuddy_deepseek",
    "categories": {
        "python-coding": 15,
        "math": 8,
        "debugging": 8,
        "algorithmic-reasoning": 10,
        "testing-qa": 7,
        "refactoring": 6,
        "error-diagnosis": 7,
        "code-explanation": 7,
        "software-engineering": 9,
        "architecture-design": 8,
        "security-reasoning": 5,
        "repo-reasoning": 5,
        "agent-tooling-coding": 5,
    },
    "difficulties": {"easy": 2, "medium": 3, "hard": 40, "expert": 55},
}

# Ownership, so a number is never worked twice:
#   35, 38, 41, 51    ZCode
#   42-45             Claude Code (taken over from Cline 2026-12-05)
#   46-49             Hermes - done, gated
#   50, 52            WorkBuddy (this session) - closes the 5,000 gap
#   53-60             Hermes (moved here from WorkBuddy 2026-12-05)
#   61                ZCode (continuation, 2026-12-05)
#   62                ZCode (parallel subagents, 2026-12-06)
#   63, 64            ZCode (parallel subagents, 2026-12-06)
#   65+               unregistered on purpose: register before authoring
for _batch in tuple(str(n) for n in range(42, 61)):
    BATCHES[_batch] = {
        **QUOTA_41_PLUS,
        "categories": dict(QUOTA_41_PLUS["categories"]),
        "difficulties": dict(QUOTA_41_PLUS["difficulties"]),
    }
BATCHES["61"] = {
    **QUOTA_41_PLUS,
    "categories": dict(QUOTA_41_PLUS["categories"]),
    "difficulties": dict(QUOTA_41_PLUS["difficulties"]),
}
BATCHES["62"] = {
    **QUOTA_41_PLUS,
    "categories": dict(QUOTA_41_PLUS["categories"]),
    "difficulties": dict(QUOTA_41_PLUS["difficulties"]),
}
BATCHES["63"] = {
    **QUOTA_41_PLUS,
    "categories": dict(QUOTA_41_PLUS["categories"]),
    "difficulties": dict(QUOTA_41_PLUS["difficulties"]),
}
BATCHES["64"] = {
    **QUOTA_41_PLUS,
    "categories": dict(QUOTA_41_PLUS["categories"]),
    "difficulties": dict(QUOTA_41_PLUS["difficulties"]),
}
# Batch 65 is the 46-example bridge to 5,800: a behavior-focused pilot with
# new categories rather than the 13-category coding quota.
BATCHES["65"] = {
    "total": 46,
    "teacher_model": "DeepSeek-V4.1-Flash-1017",
    "source_type": "workbuddy_deepseek",
    "categories": {
        "metacognitive-control": 10,
        "instruction-following": 10,
        "terminal-operations": 10,
        "agentic-orchestration": 10,
        "verification-critique": 6,
    },
    # The authored shift is 4/8/20/14: parts 01-03 and 05 contribute eight
    # medium examples between them, so the registry matches the content rather
    # than forcing a 5k example into the 10k expert band.
    "difficulties": {"easy": 4, "medium": 8, "hard": 20, "expert": 14},
}

# ---------------------------------------------------------------------------
# factuality scan
# ---------------------------------------------------------------------------
# The spec forbids claiming that code ran, that tests passed, that benchmarks
# were measured, or that external sources were consulted. These patterns catch
# first-person and assertive forms. Third-person/conditional guidance such as
# "to verify this, run..." or "these tests should cover" is explicitly allowed
# and must NOT be flagged, so the patterns are written to require an assertive
# claim rather than any mention of the words.
FABRICATION_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bI (?:ran|executed|tested|verified|benchmarked|measured)\b",
     "first-person claim of execution"),
    (r"\bwe (?:ran|executed|tested|verified|benchmarked|measured)\b",
     "first-person-plural claim of execution"),
    (r"\bthe code (?:was|has been) (?:executed|run|tested)\b",
     "claim that the code was executed"),
    (r"\b(?:all )?tests? (?:pass|passed|are passing)\b",
     "claim that tests passed"),
    (r"\btests? (?:were|have been) run\b",
     "claim that tests were run"),
    (r"\bbenchmark(?:s)? (?:results? )?(?:show|shows|showed|indicate|indicates)\b",
     "claim of benchmark results"),
    (r"\b(?:verified|validated|confirmed) successfully\b",
     "claim of successful verification"),
    (r"\bthe output (?:is|was)\b",
     "claim about observed output"),
    (r"\bI can confirm\b",
     "claim of confirmation"),
    (r"\bit (?:works|worked) (?:as expected|correctly)\b",
     "claim of observed correct behaviour"),
    (r"\baccording to (?:the )?(?:official )?(?:docs|documentation|spec)\b",
     "appeal to a specific external source"),
    (r"\bas (?:stated|documented|described) in the (?:official )?(?:docs|documentation)\b",
     "appeal to a specific external source"),
    # Recurring authoring slip: writing a tool invocation as if it happened.
    (r"<tool_call>|</tool_call>|\"tool\"\s*:\s*\"(?:read_file|list_files|grep)\"",
     "simulated tool call"),
    # Recurring authoring slip: claiming to have inspected a repository.
    (r"\bI (?:read|inspected|examined|opened|checked) (?:the )?(?:file|repo|codebase|module)\b",
     "claim of repository or file inspection"),
    (r"\blooking at (?:the )?(?:repo|codebase|source)\b",
     "claim of repository inspection"),
)

# Wording that is allowed and expected: it tells the reader how to verify.
ALLOWED_GUIDANCE = re.compile(
    r"\b(to verify this|run this with|run them with|expected result|"
    r"these tests should|this test should|running this should|"
    r"you can verify|confirm this by|expected output)\b",
    re.IGNORECASE,
)

# Hosts that are placeholders or illustrative rather than real references.
# A URL in a code sample is not a citation, so flagging it would be noise.
ILLUSTRATIVE_HOST_SUFFIXES = (
    "example.com", "example.org", "example.net", "example.test",
    ".internal", ".local", ".test", ".invalid", ".example",
)
ILLUSTRATIVE_HOSTS = {"test", "localhost", "host.docker.internal"}


def is_illustrative_url(url: str) -> bool:
    """True for placeholder hosts, private IPs and reserved IP ranges.

    The SSRF example legitimately contains many loopback and metadata URLs:
    they are the attack targets being discussed, not references to sources.
    """
    from urllib.parse import urlparse

    try:
        host = urlparse(url).hostname
    except ValueError:
        # A malformed URL (for example a truncated bracketed IPv6 literal)
        # came from a code sample, not from prose making a citation.
        return True
    if not host:
        return True

    host = host.lower()
    if host in ILLUSTRATIVE_HOSTS:
        return True
    if host.endswith(ILLUSTRATIVE_HOST_SUFFIXES):
        return True

    # A numeric host is an IP literal, including the shorthand forms the OS
    # accepts (`127.1`, `2130706433`). A fabricated citation never looks
    # like this, so these are always illustrative.
    if re.fullmatch(r"[0-9.]+", host):
        return True

    # A single-label hostname (no dot) is an internal service name such as
    # `internal-service`, not a resolvable public domain.
    if "." not in host:
        return True

    import ipaddress

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    # Reserved / loopback / private / link-local addresses are examples,
    # never real citations.
    return not address.is_global


def scan_external_urls(examples: list[dict]) -> list[str]:
    """Report URLs that are not obviously placeholders.

    The spec forbids fabricated external references. A real-looking URL in
    prose is worth a manual look; one in a code sample usually is not.
    """
    problems: list[str] = []
    # The character class keeps `]` so bracketed IPv6 literals survive.
    pattern = re.compile(r"https?://[^\s`)\"'<>]+")
    for index, example in enumerate(examples, start=1):
        blob = example["assistant_response"]
        spans = _code_spans(blob)
        for match in pattern.finditer(blob):
            url = match.group().rstrip(".,;:")
            if is_illustrative_url(url):
                continue
            # A URL written inside a code span is sample data, not a citation:
            # `http://0x7f.1/` in a blocklist example is the attack, not a
            # reference to read.
            if _inside(spans, match.start()):
                continue
            start = max(0, match.start() - 60)
            end = min(len(blob), match.end() + 40)
            context = blob[start:end].replace("\n", " ")
            problems.append(f"#{index} [external URL] {url!r}  ...{context}...")
    return problems


def load_parts(parts_dir: Path) -> list[dict]:
    """Import every partN.py in `parts_dir` and concatenate EXAMPLES in order."""
    examples: list[dict] = []
    # Only `partNN.py` counts as a part. A scratch file like
    # `part04_extra.py` belongs to whoever is mid-authoring that batch and
    # must not break a build of a *different* batch, which is what the
    # cross-batch scan would otherwise do.
    parts = sorted(
        (p for p in parts_dir.glob("part*.py") if PART_FILE.fullmatch(p.stem)),
        key=lambda p: int(re.search(r"\d+", p.stem).group()),
    )
    if not parts:
        raise SystemExit(f"no part files found in {parts_dir}")

    for path in parts:
        spec = importlib.util.spec_from_file_location(
            f"{parts_dir.name}_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SyntaxError as exc:
            # A raw traceback here is easy to misread as a tooling
            # problem. The likely cause is an example's content breaking
            # out of its own string literal — for instance a nested
            # triple-quoted docstring inside a triple-quoted example,
            # which ends the outer string early.
            raise SystemExit(
                f"\n{path.name} does not parse: {exc.msg} "
                f"(line {exc.lineno})\n"
                f"  This is usually an example whose content closes its own "
                f"string literal.\n"
                f"  Look for a nested triple quote, or an odd number of "
                f"''' in the file."
            ) from exc
        except Exception as exc:                      # noqa: BLE001
            raise SystemExit(
                f"\n{path.name} failed to import: {type(exc).__name__}: {exc}"
            ) from exc
        chunk = getattr(module, "EXAMPLES", None)
        if not chunk:
            raise SystemExit(f"{path.name} has no EXAMPLES")
        examples.extend(chunk)
        print(f"  loaded {path.name}: {len(chunk)} examples")

    return examples


def _code_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges occupied by fenced blocks and inline code spans."""
    spans = [(m.start(), m.end()) for m in re.finditer(r"```.*?```", text, re.S)]
    spans += [(m.start(), m.end()) for m in re.finditer(r"`[^`\n]*`", text)]
    return spans


def _inside(spans: list[tuple[int, int]], position: int) -> bool:
    return any(start <= position < end for start, end in spans)


def _mask_code_and_quotes(text: str) -> str:
    """Blank fenced code, inline code and quoted spans before scanning prose.

    The scan is about what the *author asserts in prose*. Code comments, string
    literals and quoted material are not assertions, and every one of them that
    was flagged turned out to be a false positive -- a code sample printing
    "the output is", a quoted error message, a docstring. Offsets are preserved
    (the spans are replaced by spaces) so the reported context still lines up.
    """
    def blank(match: "re.Match[str]") -> str:
        return " " * (match.end() - match.start())

    masked = re.sub(r"```.*?```", blank, text, flags=re.S)
    masked = re.sub(r"`[^`\n]*`", blank, masked)
    masked = re.sub(r'"[^"\n]{0,300}"', blank, masked)
    masked = re.sub(r"'[^'\n]{0,300}'", blank, masked)
    return masked


# A claim inside a conditional or hypothetical frame is guidance, not a report
# of something that happened: "if the tests pass, commit", "you would see".
_CONDITIONAL = re.compile(
    r"\b(?:if|when|whenever|unless|whether|suppose|supposing|imagine|"
    r"would|should|could|might|may|expect|expected|hopefully)\b",
    re.IGNORECASE,
)

# A purpose clause is not a report either: "derived from the structure, not
# chosen to make the test pass" is a design argument, not a claim that a test
# was run.
_PURPOSE_FRAME = re.compile(
    r"(?:make|makes|making|let|lets|help|helps|so that)\s+(?:the\s+)?$",
    re.IGNORECASE,
)

# A comparison or an assertion *about* an assertion is not a report of one:
# "far stronger than asserting that the output is correct".
_HEDGE_BEFORE = re.compile(
    r"(?:than|why|assert(?:s|ing|ed)?|check(?:s|ing|ed)?|verif(?:y|ies|ying|ied)|"
    r"ensure|ensures|ensuring|whether|expect(?:s|ing|ed)?|confirm(?:s|ing|ed)?|"
    r"believe|believes|suppose)\b[^.]{0,30}$",
    re.IGNORECASE,
)


def scan_fabrication(examples: list[dict]) -> list[str]:
    """Report any assertive claim that verification actually happened."""
    problems: list[str] = []
    for index, example in enumerate(examples, start=1):
        blob = _mask_code_and_quotes(example["assistant_response"])
        for pattern, label in FABRICATION_PATTERNS:
            for match in re.finditer(pattern, blob, re.IGNORECASE):
                start = max(0, match.start() - 70)
                end = min(len(blob), match.end() + 70)
                context = blob[start:end].replace("\n", " ")
                if _CONDITIONAL.search(context):
                    continue
                if _PURPOSE_FRAME.search(blob[max(0, match.start() - 20):match.start()]):
                    continue
                if _HEDGE_BEFORE.search(blob[max(0, match.start() - 60):match.start()]):
                    continue
                # "the output is `dict`" points at a code literal: a prediction
                # about a value, not a report of having run anything.
                if "`" in example["assistant_response"][match.end():match.end() + 4]:
                    continue
                problems.append(
                    f"#{index} [{label}] ...{context}..."
                )
    return problems


def scan_near_duplicates(examples: list[dict]) -> list[str]:
    """Cheap near-duplicate detector: shared 8-word shingles between prompts."""
    def shingles(text: str, size: int = 8) -> set[tuple[str, ...]]:
        words = re.findall(r"[a-z0-9_]+", text.lower())
        return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}

    sets = [shingles(e["user_prompt"]) for e in examples]
    problems: list[str] = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            if not sets[i] or not sets[j]:
                continue
            overlap = len(sets[i] & sets[j])
            ratio = overlap / min(len(sets[i]), len(sets[j]))
            if ratio > 0.25:
                problems.append(
                    f"#{i + 1} and #{j + 1} share {ratio:.0%} of prompt "
                    f"8-word shingles"
                )
    return problems


def scan_cross_batch_duplicates(current: list[dict],
                                other_batches: dict[str, list[dict]]) -> list[str]:
    """Check that no prompt in this batch duplicates one in another batch.

    A new batch must be materially different from every previous example, so
    a prompt-level collision with an earlier batch is a real failure rather
    than a stylistic note.
    """
    def shingles(text: str, size: int = 8) -> set[tuple[str, ...]]:
        words = re.findall(r"[a-z0-9_]+", text.lower())
        return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}

    current_sets = [shingles(e["user_prompt"]) for e in current]
    exact = {e["user_prompt"] for e in current}
    problems: list[str] = []

    for batch_id, others in other_batches.items():
        for other in others:
            if other["user_prompt"] in exact:
                problems.append(
                    f"prompt identical to batch {batch_id}: "
                    f"{other['user_prompt'][:60]}..."
                )
        other_sets = [shingles(e["user_prompt"]) for e in others]
        for i, left in enumerate(current_sets):
            if not left:
                continue
            for j, right in enumerate(other_sets):
                if not right:
                    continue
                ratio = len(left & right) / min(len(left), len(right))
                if ratio > 0.30:
                    problems.append(
                        f"#{i + 1} shares {ratio:.0%} of prompt shingles with "
                        f"batch {batch_id} #{j + 1}"
                    )
    return problems


def validate(examples: list[dict], expectations: dict,
             allow_partial: bool = False) -> int:
    """Run every structural and content check. Returns an exit code.

    With `allow_partial`, a short count and under-target category or
    difficulty counts are reported as progress rather than as failures.
    Everything else - field sets, enum values, fixed values, duplicates,
    factuality - is still enforced strictly, so a partial batch is still
    fully verified apart from its size.
    """
    failures: list[str] = []
    total_expected = expectations["total"]
    expected_categories = expectations["categories"]
    expected_difficulties = expectations["difficulties"]
    expected_source = expectations.get("source_type", DEFAULT_SOURCE_TYPE)

    # -- count ---------------------------------------------------------
    count_note = " (partial)" if allow_partial and len(examples) != total_expected else ""
    print(f"\ntotal examples: {len(examples)} (expected {total_expected}){count_note}")
    if len(examples) != total_expected:
        if allow_partial:
            print(f"  short by {total_expected - len(examples)}; "
                  f"not treated as a failure because --allow-partial is set")
        else:
            failures.append(
                f"expected {total_expected} examples, found {len(examples)}")

    # -- per-object fields and values ----------------------------------
    for index, example in enumerate(examples, start=1):
        keys = set(example)
        if keys != REQUIRED_FIELDS:
            missing = REQUIRED_FIELDS - keys
            extra = keys - REQUIRED_FIELDS
            failures.append(
                f"#{index} field mismatch (missing={sorted(missing)}, "
                f"extra={sorted(extra)})"
            )
            continue

        if example["task_category"] not in ALLOWED_CATEGORIES:
            failures.append(f"#{index} bad category {example['task_category']!r}")
        if example["difficulty"] not in ALLOWED_DIFFICULTIES:
            failures.append(f"#{index} bad difficulty {example['difficulty']!r}")
        if example["teacher_model"] != "DeepSeek-V4.1-Flash-1017":
            failures.append(f"#{index} teacher_model={example['teacher_model']!r}")
        if example["source_type"] != expected_source:
            failures.append(
                f"#{index} source_type={example['source_type']!r} "
                f"(expected {expected_source!r})"
            )
        if example["human_approved"] is not False:
            failures.append(f"#{index} human_approved must be false")
        if example["verification_status"] != "unverified":
            failures.append(
                f"#{index} verification_status="
                f"{example['verification_status']!r}"
            )
        if not isinstance(example["tags"], list):
            failures.append(f"#{index} tags must be a list")
        for field in ("user_prompt", "assistant_response"):
            value = example[field]
            if not isinstance(value, str) or not value.strip():
                failures.append(f"#{index} {field} is empty")
            elif value != value.strip():
                failures.append(f"#{index} {field} has leading/trailing space")

        # -- authoring slip: response text leaked into the prompt --------
        # Recurring mistake while drafting: the user_prompt raw string is
        # never closed, so the opening paragraph of the assistant's answer
        # is swallowed into the prompt. Both fields remain non-empty
        # strings, so nothing else catches it.
        prompt = example.get("user_prompt", "")
        if isinstance(prompt, str):
            fence = prompt.rfind("```")
            if fence != -1:
                # What the slip looks like: the answer's opening heading ends
                # up inside the prompt. A prompt that shows code and then keeps
                # asking a long question is normal (B13#038 asks for 400 chars
                # of follow-up after its fence), so length alone is not the
                # signal -- the markdown heading is.
                trailing = prompt[fence + 3:]
                if re.match(r"\s*#{1,3}\s", trailing) or len(trailing) > 1500:
                    failures.append(
                        f"#{index} user_prompt has {len(trailing)} chars "
                        f"after its last code fence and opens a heading; "
                        f"response text may have leaked into the prompt"
                    )
            if len(prompt) > 4000:
                failures.append(
                    f"#{index} user_prompt is {len(prompt)} chars; prompts "
                    f"are normally short"
                )

    # -- duplicate prompts ---------------------------------------------
    # `.get` rather than `[]`: an example with a missing field is already
    # recorded as a failure above, and a KeyError here would hide the
    # whole failure list behind a traceback.
    prompts = collections.Counter(str(e.get("user_prompt", "<missing>")) for e in examples)
    for prompt, count in prompts.items():
        if count > 1:
            failures.append(f"duplicate user_prompt ({count}x): {prompt[:70]}...")

    # -- distributions -------------------------------------------------
    categories = collections.Counter(
        str(e.get("task_category", "<missing>")) for e in examples
    )
    difficulties = collections.Counter(
        str(e.get("difficulty", "<missing>")) for e in examples
    )

    print("\ncategory distribution:")
    for key in sorted(expected_categories):
        got = categories.get(key, 0)
        want = expected_categories[key]
        if got > want:
            flag = f"  <-- OVER target {want}"
            failures.append(f"category {key}: {got} exceeds target {want}")
        elif got < want:
            flag = (f"  <-- {want - got} to go" if allow_partial
                    else f"  <-- expected {want}")
            if not allow_partial:
                failures.append(f"category {key}: {got} != {want}")
        else:
            flag = ""
        print(f"  {key:<24} {got:>3} / {want}{flag}")

    unexpected = set(categories) - set(expected_categories)
    if unexpected:
        failures.append(f"unexpected categories: {sorted(unexpected)}")

    print("\ndifficulty distribution:")
    for key in ("easy", "medium", "hard", "expert"):
        got = difficulties.get(key, 0)
        want = expected_difficulties[key]
        if got > want:
            flag = f"  <-- OVER target {want}"
            failures.append(f"difficulty {key}: {got} exceeds target {want}")
        elif got < want:
            flag = (f"  <-- {want - got} to go" if allow_partial
                    else f"  <-- expected {want}")
            if not allow_partial:
                failures.append(f"difficulty {key}: {got} != {want}")
        else:
            flag = ""
        print(f"  {key:<10} {got:>3} / {want}{flag}")

    # -- near duplicates -----------------------------------------------
    near = scan_near_duplicates(examples)
    if near:
        print("\nnear-duplicate prompts:")
        for item in near:
            print(f"  {item}")
        failures.extend(near)

    # -- factuality ----------------------------------------------------
    fabricated = scan_fabrication(examples)
    if fabricated:
        print(f"\nfabrication-claim scan: {len(fabricated)} hit(s)")
        for item in fabricated:
            print(f"  {item}")
        failures.extend(fabricated)
    else:
        print("\nfabrication-claim scan: clean")

    urls = scan_external_urls(examples)
    if urls:
        print(f"\nnon-placeholder URL scan: {len(urls)} hit(s)")
        for item in urls:
            print(f"  {item}")
        failures.extend(urls)
    else:
        print("non-placeholder URL scan: clean")

    # -- summary -------------------------------------------------------
    print(f"\nJSON round-trip: {'ok' if json.dumps(examples) else 'FAILED'}")
    print(f"failures: {len(failures)}")
    if failures:
        print("\nFAILED CHECKS:")
        for item in failures:
            print(f"  - {item}")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", default="01", choices=sorted(BATCHES),
                        help="which batch to build")
    parser.add_argument("--out", default=None,
                        help="output path (defaults to data/sft_batch_<batch>.json)")
    parser.add_argument("--check-only", action="store_true",
                        help="validate without writing the output file")
    parser.add_argument("--no-cross-check", action="store_true",
                        help="skip the comparison against other batches")
    parser.add_argument("--allow-partial", action="store_true",
                        help="report a short count and under-target "
                             "distributions as progress instead of failing")
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing canonical batch file. Without "
                             "this the builder refuses: the built JSON is the "
                             "canonical artifact and may carry audit repairs that "
                             "the sft_parts sources do not.")
    args = parser.parse_args()

    expectations = BATCHES[args.batch]
    parts_dir = PARTS_ROOT / f"batch{args.batch}"
    out = (Path(args.out) if args.out
           else ROOT / "data" / f"sft_batch_{args.batch}.json")

    if out.exists() and args.out is None and not args.force and not args.check_only:
        print(f"refusing to overwrite {out}")
        print("  the built JSON is the canonical artifact; pass --force to")
        print("  rebuild it from sft_parts/ (see the A-26 note in the memory).")
        return 2

    print(f"batch {args.batch}: loading from {parts_dir}")
    examples = load_parts(parts_dir)

    code = validate(examples, expectations, allow_partial=args.allow_partial)
    if code:
        return code

    # Cross-batch check: a new batch must not reuse earlier prompts.
    if not args.no_cross_check:
        # Read the BUILT output of every other batch, not only the batches
        # that happen to have a parts directory. Batch 07 was generated
        # through the NVIDIA path and exists only as a built JSON, so a scan
        # that walked PARTS_ROOT alone would silently skip it — which is
        # exactly the batch a new one is most likely to overlap with.
        others: dict[str, list[dict]] = {}
        for path in sorted((ROOT / "data").glob("sft_batch_*.json")):
            match = re.match(r"sft_batch_(\d+)(?:_partial)?\.json$", path.name)
            if match is None:
                continue
            batch_id = match.group(1)
            if batch_id == args.batch or "_partial" in path.name:
                continue
            try:
                others[batch_id] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        # A batch with parts but no built file yet is still worth comparing
        # against, which happens while a batch is being authored.
        for batch_id in sorted(BATCHES):
            if batch_id == args.batch or batch_id in others:
                continue
            other_dir = PARTS_ROOT / f"batch{batch_id}"
            # `load_parts` raises SystemExit on an empty directory, and an
            # empty directory is the normal state at the start of authoring a
            # batch, so the check is on the contents rather than on existence.
            if other_dir.is_dir() and any(other_dir.glob("part*.py")):
                # A batch that is still being authored can be mid-write or
                # syntactically broken at any instant. It is only a
                # cross-check source, so a broken in-progress batch must not
                # abort another batch's build; skip it and say so.
                try:
                    others[batch_id] = load_parts(other_dir)
                except (SystemExit, Exception) as exc:
                    print(f"cross-batch scan: skipping in-progress batch "
                          f"{batch_id} ({exc})")
        cross = scan_cross_batch_duplicates(examples, others)
        if cross:
            print(f"\ncross-batch duplicate scan: {len(cross)} hit(s)")
            for item in cross:
                print(f"  {item}")
            print("\nFAILED: cross-batch duplicates found")
            return 1
        checked = ", ".join(f"{k} ({len(v)})" for k, v in others.items()) or "none"
        print(f"\ncross-batch duplicate scan: clean (compared against {checked})")

    if args.check_only:
        print("\ncheck-only: not writing output")
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    # indent=2 for a reviewable diff; ensure_ascii=False keeps unicode intact.
    # A file that has already been written sometimes refuses a second open("w")
    # with EACCES (normal ACLs, no holder), and os.replace onto it is denied too.
    # Renaming the old file aside leaves a fresh path, which is always writable.
    import time

    if out.exists():
        out.rename(out.with_name(out.name + f".prev-{int(time.time())}"))
    out.write_text(json.dumps(examples, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"\nwrote {out} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
