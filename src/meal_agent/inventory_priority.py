"""Soft menu preference for existing stock, never a protein restriction."""
from decimal import Decimal


def inventory_priority(catalog,inventory):
    stock={i['ingredient']:Decimal(str(i['quantity'])) for i in inventory if Decimal(str(i['quantity']))>0}
    protein_groups={'poultry','chicken','pork','beef','lamb','duck','fish','shrimp','egg','legume'}
    proteins={k for k,f in catalog['foods'].items() if f['group'] in protein_groups}
    owned_proteins=proteins & stock.keys()

    def score(need):
        # Each stock item contributes at most one, regardless of its units/mass.
        # Buying more of it or inflating a portion cannot increase this score
        # once its available amount is covered. Normal portion distance is
        # handled by the caller before this preference.
        used=[min(need.get(k,Decimal(0)),amount)/amount for k,amount in stock.items()]
        new_proteins=len({k for k,v in need.items() if v>0 and k in proteins and k not in stock}) if owned_proteins else 0
        return (-sum(v>0 for v in used),-sum(used,Decimal(0)),new_proteins)
    return score


def stocked_main_coverage(catalog,inventory):
    """Soft diversity of actually used stocked main proteins, not a hard quota.

    Exact owned-profile use ranks first; then retain stocked main categories even
    when a different profile must be bought. Category coverage is not a claim of
    using the owned cut. Do not count an egg side as a distinct main. Explicit swap filters and
    feasibility remain the caller's responsibility.
    """
    normalize=lambda group: 'chicken' if group=='poultry' else group
    groups={'chicken','pork','beef','lamb','duck','fish','shrimp','egg','legume'}
    owned={}
    for item in inventory:
        group=normalize(catalog['foods'][item['ingredient']]['group'])
        if Decimal(str(item['quantity']))>0 and group in groups:
            owned.setdefault(group,set()).add(item['ingredient'])
    mains={r['id']:normalize(r.get('group')) for r in catalog['recipes']}
    def score(meals):
        covered=set();categories=set()
        for meal in meals:
            group=mains.get(meal['recipe_id'])
            if group in owned:categories.add(group)
            if any(Decimal(str(meal['ingredients_g'].get(k,0)))>0 for k in owned.get(group,set())):
                covered.add(group)
        return (-len(covered),-len(categories))
    return score
