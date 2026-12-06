"""Disclosed recipe-complexity proxies, never cooking-time or health guarantees."""
import re

SIMPLE_LABELS = frozenset({
    'easy meal preference', 'simple meal preference', 'easy meals',
    'simple meals', 'easy recipes', 'simple recipes',
})
SIMPLE_NOTICE = ('Simpler choices are preferred after your confirmed conditions and existing stock: '
                 'fewer quantified ingredients, then fewer/shorter written steps. '
                 'This is a recipe-text proxy, not verified cooking time or difficulty.')


def simplicity_score(value):
    ingredients = value.get('ingredients_g', value.get('ingredients', {}))
    steps = value.get('steps', [])
    # Incomplete text is not evidence of simplicity.
    return (len(ingredients) or 10000, len(steps) or 10000,
            sum(len(s) for s in steps) or 1000000)


def menu_preference_score(meals, request):
    if not request.get('prefer_simple'):
        return ()
    scores = [simplicity_score(m) for m in meals]
    return tuple(sum(s[i] for s in scores) for i in range(3))


def simple_utterance(text):
    """Only standalone style edits; compound requests stay with the model parser."""
    value = text.strip().casefold().strip('.!?。！？')
    value = re.sub(r'^(?:please |can you |could you )', '', value)
    value = re.sub(r'^help (?:me )?', '', value)
    if re.fullmatch(r"(?:make (?:it|them) )?(?:less complicated|less of a hassle)|(?:nothing|not too) (?:complicated|fancy)|(?:i (?:want|need) )?something (?:simple|easy)|(?:these|this|that)(?: meals?)? (?:is|are) too (?:complicated|much work)|(?:don't|do not) make (?:it|them) (?:so )?complicated", value):
        return True
    if re.fullmatch(r'(?:(?:choose|recommend|plan|make|suggest|give me|i want|i would like) )?'
                    r'(?:(?:me|some|a|my|the|these) )*(?:easy|easier|simple|simpler)(?: to (?:cook|make))?'
                    r'(?: (?:meals?|recipes?|lunches|dishes|food|choices))?(?: please)?', value):
        return True
    if re.fullmatch(r'(?:make|keep) (?:it|them|the meals|my meals) (?:simple|simpler|easy|easier)', value):
        return True
    if value in {'简单一点', '简单点', '做简单一点的饭', '推荐简单的菜', '想要简单一点的饭',
                 '别这么麻烦', '不要这么麻烦', '太麻烦了，简单一点', '太麻烦了,简单一点', '省事一点', '别太复杂', '随便点', '做点省事的'}:
        return True
    if value in {'clear simplicity preference', 'stop preferring simple recipes', '不用优先简单的菜'}:
        return False
    return None


def vague_style(text):
    value = text.strip().casefold().strip('.!?。！？')
    value = re.sub(r'^(?:please |can you |could you )', '', value)
    if re.fullmatch(r'(?:(?:make|choose|recommend|plan|i want) )?(?:(?:me|some|my|the|these|it|them) )*'
                    r'(?:healthy|healthier|cheap|cheaper|budget)(?: (?:meals?|recipes?|lunches|food))?', value):
        return 'budget' if re.search(r'cheap|budget', value) else 'health'
    return {'健康一点':'health', '健康点':'health', '便宜一点':'budget', '便宜点':'budget'}.get(value)
