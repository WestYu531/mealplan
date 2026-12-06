"""Version-two interpretations; the version-one source and outputs stay intact."""
import re,copy
from .source_quantity_choices import interpretation as v1
from .allrecipes_audit import NUMBER

def interpretation(raw,parser):
    text=raw;notes=[]
    # Standalone T/t convention. Never reinterpret the T in '2 Tomatoes'.
    pattern=re.compile(r'^('+NUMBER+r')\s*([Tt])(?:\.\s*|\s+)(.+)$')
    m=pattern.fullmatch(text)
    if m:
        unit='tablespoon' if m[2]=='T' else 'teaspoon';text=m[1]+' '+unit+' '+m[3];notes.append('project_T_t_measure_convention')
    r=v1(text,parser);r['schema_version']='source-quantity-choice-2'
    r['original_raw_line']=raw;r['original_parsed_evidence']=copy.deepcopy(parser.line(raw))
    parser_notes=r['interpreted_quantity'].get('project_parser_notes',[])
    r['project_choices']=list(dict.fromkeys(r['project_choices']+notes+parser_notes))
    if notes or r['interpreted_quantity'].get('project_qualitative_quantity') or r['interpreted_quantity'].get('project_implicit_count'):
        r['quantity_is_project_estimate']=True;r['quantity_estimate_kind']='explicit_project_measure_convention'
    elif r['source_range'] is not None:r['quantity_estimate_kind']='source_range_midpoint'
    else:r['quantity_estimate_kind']='source_quantity_or_unit_normalization'
    r['interpretation_is_not_a_source_fact']=bool(r['project_choices'])
    return r
