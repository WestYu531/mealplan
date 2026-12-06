"""Keep source inspiration, source authorship and adaptation licensing separate."""
from .source_links import browsable_url


def component_sources(component):
    ref=component['reference'];notes=component['adaptation_notes']
    if ref.get('publisher')=='RecipeNLG':
        lines=[f"Original recipe: [{ref['title']}]({browsable_url(ref['url'])}) · RecipeNLG corpus record {ref['corpus_record']}.",
            'Displayed portions and nutrition are project input estimates, not author serving or measured nutrition claims. Original methods are retained; source content is not relicensed as project-authored text.',
            f"[Dataset access and terms]({ref['license_url']}) · Original source text hash: `{ref['source_text_sha256']}`."]
    elif ref.get('publisher')=='Food.com':
        lines=[f"Source inspiration: [{ref['title']}]({ref['url']}) · Food.com. Original source-page licensing is not asserted.",
            f"Project formulation {component['recipe_id']}: the measured inputs, methods and changes are included in this plan and its JSON download. Only the project-authored adaptation is [CC BY-SA 4.0]({ref['license_url']}); original source instructions are not redistributed."]
    elif component['role']=='staple_component':
        lines=[f"Project-authored staple: [{ref.get('title',ref['key'])}]({ref['url']}) · [CC BY-SA 4.0]({ref['license_url']}).",
            'Nutrition is calculated from the linked FDC profiles; this is not an original recipe author’s nutrient analysis.']
    else:
        lines=[f"Reference: [{ref.get('title',ref['key'])}]({ref['url']}); project-adapted, [CC BY-SA 4.0]({ref['license_url']}).",
            f"Wikibooks contributors; snapshot collected by Gosse Minnema. [Contributor history]({ref['history_url']}).",
            'Project formulation / Project quantities and adaptations: [English specifications](https://github.com/WestYu531/mealplan/blob/main/config/western_recipes_en_v1/recipes.json), recipe ID '+component['recipe_id'].split(':')[-1]+'.']
    return [*lines,*['Adaptation: '+note for note in notes]]
