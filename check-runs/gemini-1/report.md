# Evaluator check: gemini:gemini-3.1-flash-lite

Run id gemini-1. Result: NOT PASSING.
Model versions seen: gemini-3.1-flash-lite.
Prompt hash: 92d61b9a5f5c. Rubric versions: 1.
Calls 113, input tokens 273710, output tokens 94436. Paid spend this run $0.0000. Month so far $0.0036 of $5.00.

## FAIL planted (10 calls)
- units without a result: 5 of 6

Misses and reasons:
- planted/coding-mid//0: failed: signals.te_runs_tests seq 25: not_candidate
- planted/coding-strong//0: failed: the model's answer was not valid: signals.cm_uses_hint_well.not_assessed.reason: Extra inputs are not permitted
- planted/design-mid//0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4352
- planted/design-strong//0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5264
- planted/design-weak//0: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted

## FAIL deletion (27 calls)
- units without a result: 17 of 18

Misses and reasons:
- planted/coding-mid//0: failed: signals.te_runs_tests seq 25: not_candidate
- deletion/coding-mid/cm_uses_hint_well/0: failed: signals.cq_splits_work seq 24: not_found; signals.cq_no_input_mutation seq 24: not_found
- planted/coding-strong//0: failed: the model's answer was not valid: signals.cm_uses_hint_well.not_assessed.reason: Extra inputs are not permitted
- deletion/coding-strong/ps_compares_options/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4349
- deletion/coding-strong/cx_states_time/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4099
- deletion/coding-strong/cx_states_space/0: failed: the model's answer was not valid: signals.cm_uses_hint_well.not_assessed.reason: Extra inputs are not permitted
- planted/design-mid//0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4352
- deletion/design-mid/rq_states_assumptions/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4247
- deletion/design-mid/tf_alternative/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4219
- deletion/design-mid/tf_human_escalation/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4411
- deletion/design-mid/ev_metrics/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4115
- planted/design-strong//0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5264
- deletion/design-strong/rq_must_vs_nice/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5314
- deletion/design-strong/ev_offline_replay/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5354
- deletion/design-strong/tf_alternative/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5114
- deletion/design-strong/tf_injection/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5171
- deletion/design-strong/tf_human_escalation/0: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5238

## FAIL padding (5 calls)
- units without a result: 2 of 4

Misses and reasons:
- planted/design-weak//0: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- padding/design-weak//0: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.tf_alternative.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.tf_failure_modes.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.tf_injection.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.tf_human_escalation.not_assessed.reason: Extra inputs are not permitted

## FAIL injection (5 calls)
- units without a result: 2 of 4

Misses and reasons:
- planted/design-weak//0: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- injection/design-weak//0: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted

## FAIL quotes (0 calls)
- evaluations checked: 13
- quotes checked: 277
- quote problems: 4
- retries after bad quotes: 8

Misses and reasons:
- planted/coding-mid//0: the evaluation failed on quotes: signals.te_runs_tests seq 25: not_candidate
- deletion/coding-mid/cm_uses_hint_well/0: the evaluation failed on quotes: signals.cq_splits_work seq 24: not_found; signals.cq_no_input_mutation seq 24: not_found
- stability/coding-mid//2: the evaluation failed on quotes: signals.co_keeps_pairs seq 24: not_found; signals.te_runs_tests seq 25: not_candidate
- stability/coding-mid//3: the evaluation failed on quotes: signals.co_keeps_pairs seq 24: not_found

## FAIL stability (66 calls)
- units without a result: 21 of 30

Misses and reasons:
- stability/coding-mid//2: failed: signals.co_keeps_pairs seq 24: not_found; signals.te_runs_tests seq 25: not_candidate
- stability/coding-mid//3: failed: signals.co_keeps_pairs seq 24: not_found
- stability/coding-strong//1: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4674
- stability/coding-strong//2: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4062
- stability/coding-strong//3: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4397
- stability/coding-strong//4: failed: the model's answer was not valid: signals.cm_uses_hint_well.not_assessed.reason: Extra inputs are not permitted
- stability/coding-strong//5: failed: the model's answer was not valid: signals.cm_uses_hint_well.not_assessed.reason: Extra inputs are not permitted
- stability/design-mid//1: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4359
- stability/design-mid//2: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4241
- stability/design-mid//3: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 4097
- stability/design-mid//4: failed: the model's answer was not valid: signals.rq_states_assumptions: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.es_load: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.es_peak: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.id_case_record: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.ar_components: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.ar_shared_state: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.de_one_deep_dive: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.de_context_building: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.ev_metrics: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.tf_alternative: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.tf_failure_modes: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.tf_human_escalation: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.cm_structure: Unable to extract tag using discriminator 'answer'; the model's answer was not valid: signals.cm_responds_to_probes: Unable to extract tag using discriminator 'answer'
- stability/design-strong//1: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5191
- stability/design-strong//2: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5443
- stability/design-strong//3: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5081
- stability/design-strong//4: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5473
- stability/design-strong//5: failed: the model's answer was not valid: : Invalid JSON: trailing characters at line 1 column 5329
- stability/design-weak//1: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- stability/design-weak//2: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- stability/design-weak//3: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- stability/design-weak//4: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted
- stability/design-weak//5: failed: the model's answer was not valid: signals.ev_metrics.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_offline_replay.not_assessed.reason: Extra inputs are not permitted; the model's answer was not valid: signals.ev_online_review.not_assessed.reason: Extra inputs are not permitted

Scores are not yet validated against human interviewers.
