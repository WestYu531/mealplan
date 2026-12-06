"""Source-preserving qualitative measures and ordinary-seasoning roles.

Qualitative-dose values are explicit project prescriptions, not recovered
author measurements. Calorie-bearing inputs never become ordinary seasonings.
"""
import copy,re
from functools import lru_cache
from fractions import Fraction
from .recipe_recovery import Recovery,fraction
from .allrecipes_audit import NUMBER
from .calculability_audit import fraction_text

class PlanningRecovery(Recovery):
    def __init__(self,policy,screen_policy):
        policy=copy.deepcopy(policy)
        for unit,names in {'carton':['carton','cartons'],'container':['container','containers'],'bottle':['bottle','bottles'],'tub':['tub','tubs'],'tin':['tin','tins']}.items():
            policy['unit_aliases'][unit]=names
            if unit not in policy['package_units']:policy['package_units'].append(unit)
        super().__init__(policy,screen_policy)
    @lru_cache(maxsize=131072)
    def line(self,raw):
        original=Recovery.line(self,raw);p=copy.deepcopy(original);notes=[]
        if re.fullmatch(r'for (?:the )?(?:salad|dressing|sauce|marinade|filling|topping|crust|garnish|pasta|meatballs?):?',raw.strip(),re.I):
            p.update(role='metadata',quantity_clue=False,project_parser_notes=['non_ingredient_section_heading']);return p
        if not raw.strip() or re.fullmatch(r'(?:for (?:the )?)?[a-z][a-z ,&/() -]{0,70}:',raw.strip(),re.I):
            p.update(role='metadata',quantity_clue=False,project_parser_notes=['non_ingredient_section_heading']);return p
        text=fraction_text(raw)
        implied=re.fullmatch(r'(?:a |an )?(head|clove|stalk|bunch|sprig|piece|slice|ear) of (.+)',text)
        if implied:
            p=copy.deepcopy(Recovery.line(self,'1 '+implied[1]+' '+implied[2]));p['raw_line']=raw;p['project_implicit_count']=True;notes.append('singular_count_measure_interpreted_as_one')
        drops=re.fullmatch(r'('+NUMBER+r')\s+drops?\s+(?:of\s+)?(.+)',text)
        if drops:
            q=fraction(drops[1]);replacement=str(q/Fraction(20))+' milliliter '+drops[2]
            p=copy.deepcopy(Recovery.line(self,replacement));p['raw_line']=raw;p['project_qualitative_quantity']=dict(policy='project-drop-0.05ml-1',standardized_text=replacement,not_an_author_measurement=True);notes.append('project_drop_volume_0_05ml')
        package=re.fullmatch(r'('+NUMBER+r')\s+(cans?|packages?|pkgs?\.?|cartons?|containers?|tubs?|jars?|boxes?|bags?|bottles?|tins?)\s*\(('+NUMBER+r')\s*(oz\.?|ounces?|g|grams?|lb\.?|pounds?)\)\s*(.+)',text)
        if package:
            normalized=package[1]+' ('+package[3]+' '+package[4]+') '+package[2]+' '+package[5]
            p=copy.deepcopy(Recovery.line(self,normalized));p['raw_line']=raw
            notes.append('source_package_size_parenthesis_reordered')
        measure=re.fullmatch(r'(?:(?P<n>'+NUMBER+r'|a|an|one)\s+)?(?P<u>dashes|dash|pinches|pinch|smidgens|smidgen|drizzles|drizzle|knobs|knob|handfuls|handful)(?:\s+of)?\s+(?P<food>.+)',text)
        if measure:
            q=Fraction(1) if measure['n'] in {None,'a','an','one'} else fraction(measure['n'])
            u=measure['u'];food=measure['food']
            if q and q>0:
                if u.startswith('knob') and re.fullmatch(r'(?:softened |melted )?(?:butter|margarine)',food):replacement=str(q*10)+' g '+food
                elif u.startswith('handful'):replacement=str(q*30)+' g '+food
                elif u.startswith('drizzle') and re.search(r'\b(oil|vinegar|honey|syrup)\b',food):replacement=str(q)+' teaspoon '+food
                elif u.startswith(('dash','pinch','smidgen')):
                    factor=Fraction(1,8) if u.startswith('dash') else Fraction(1,16) if u.startswith('pinch') else Fraction(1,32)
                    replacement=str(q*factor)+' teaspoon '+food
                else:replacement=None
                if replacement:
                    p=copy.deepcopy(Recovery.line(self,replacement));p['raw_line']=raw;p['project_qualitative_quantity']=dict(original_measure=u,standardized_text=replacement,policy='project-qualitative-measures-1',not_an_author_measurement=True)
                    notes.append('explicit_project_qualitative_quantity')
        if p['alternative'] and p['quantity_rational'] is not None and not p['vague_or_optional'] and not p['unit_ambiguous'] and p['role'] in {'core','high_impact'}:
            variants=re.split(r'\bor\b',p['food_text'],flags=re.I)
            first=variants[0].rstrip(' (,')
            if len(variants)==2 and not re.search(r'\d',variants[1]) and re.search(r'\b(?:butter|margarine|milk|cream|chicken|beef|pork|lamb|fish|salmon|tuna|rice|pasta|flour|oil|cheese|yogurt|broth|stock)\b',first):
                prefix=p['normalized_line'][:-len(p['food_text'])]
                selected=copy.deepcopy(Recovery.line(self,prefix+first))
                if selected['quantity_clue']:
                    p=selected;p['raw_line']=raw;p['source_listed_alternative_selected']=first
                    notes.append('explicit_source_listed_food_alternative_selected_for_project_version')
        food=re.sub(r'\([^)]*\)','',p['food_text']).strip()
        food=re.sub(r'\b(?:to taste|as needed|as desired|optional)\b','',food).strip()
        food=re.sub(r'^(?:(?:a |an |one )?(?:little|some|few|pinch|dash|sprig|bunch|handful|drop)s?(?: of)?\s+)+','',food)
        food=re.sub(r'\b(?:freshly|fresh|finely|coarsely|ground|chopped|minced|dried|crushed|divided)\b','',food);food=' '.join(food.split())
        if re.fullmatch(r'(?:(?:boiling|hot|warm|cold|lukewarm|tap|filtered|bottled)\s+)*water',food):
            p['role']='ordinary';food='water';notes.append('plain_water_temperature_does_not_change_food_identity')
        if food in {'white sugar','white granulated sugar'}:
            p['project_food_alias']='granulated sugar';notes.append('white_granulated_sugar_synonym')
        if food=='apple cider vinegar':
            p['project_food_alias']='cider vinegar';notes.append('apple_cider_vinegar_synonym')
        if food in {'kosher salt','sea salt','table salt','coarse salt','coarse sea salt'}:
            food='salt';p['role']='ordinary';notes.append('ordinary_salt_type')
        ordinary=self.ordinary|{'garlic salt','celery salt','onion salt','seasoned salt','seasoning salt','seasoning','seasonings','bayleaf','bayleaves','peppercorn','peppercorns','black peppercorns','white peppercorns','whole peppercorns','whole black peppercorns','whole white peppercorns','clove','cloves','whole cloves','garam masala','cajun seasoning','lemon pepper','old bay seasoning','creole seasoning','accent','monosodium glutamate'}
        components=[x.strip() for x in re.split(r'\s+(?:and|or)\s+|,|&',food) if x.strip()]
        components=[re.sub(r'^(?:kosher|sea|table|coarse(?: sea)?) salt$','salt',x) for x in components]
        if p['role']=='ordinary' and components and not all(x in ordinary for x in components):
            p['role']='high_impact' if self.high.search(food) else 'core';p['quantity_clue']=False
            p['source_input_mass_g_rational']=None;p['package_gross_mass_g_rational']=None
            notes.append('compound_material_line_needs_separation')
        if components and all(x in ordinary for x in components):
            # Large explicit herb/spice inputs remain material unless mapped.
            large=False
            if p['quantity_clue']:
                q=Fraction(p['quantity_rational'])
                large=(p['unit']=='cup' and q>=Fraction(1,4)) or (p['kind']=='mass' and Fraction(p['source_input_mass_g_rational'])>=15)
            if large and components not in [['water'],['salt']] and p['role']=='ordinary':p['role']='core';notes.append('large_seasoning_quantity_treated_as_material_input')
            if not large and p['role']!='ordinary':p['role']='ordinary';notes.append('ordinary_seasoning_identity_recovered')
        if food=='pepper' and p['kind'] in {'count','count_or_unit_unspecified'} and p['quantity_clue'] and re.search(r'\b(chopped|diced|seeded|halved)\b',p['food_text']):
            p['role']='core';p['project_food_alias']='green bell pepper';notes.append('counted_chopped_pepper_interpreted_as_bell_pepper')
        if notes:p['project_parser_notes']=notes;p['original_parser_role']=original['role']
        return p
