"""Batch composition does not require an invented author serving count."""


def batch_blocker(record, policy):
    if policy['require_meal_hint'] and not record['meal_hint']:
        return 'not_meal_hint'
    if policy['require_core_quantity_clues'] and not record['core_quantity_clues']:
        return 'major_quantity_missing_or_ambiguous'
    if policy['block_unverified_legacy_amounts'] and record['legacy_amounts_unverified']:
        return 'legacy_amounts_not_crosschecked'
    if set(record['reference_statuses']) & set(policy['blocked_reference_statuses']):
        return 'source_numeric_or_unit_conflict'
    return None
