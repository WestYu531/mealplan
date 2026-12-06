"""Read-only RAG panel shared by recipe exploration and measured plans."""
import copy
import json
import streamlit as st
from .grounded_answers import answer_question, digest, source_passage_url
from .source_links import browsable_url


def render_grounded_answer(root, *, request=None, plan=None, key_prefix):
    # Changing scope/data invalidates displayed answers; the actual plan is never edited.
    context = digest(dict(request=request, plan=plan))
    answer_key = key_prefix + '_answer'
    with st.expander('🤖 Ask the local model · answers with source passages'):
        st.caption('Read-only questions about these recipes or this saved plan. Answers quote supporting evidence; this does not change your menu.')
        with st.form(key_prefix + '_form'):
            question = st.text_input('Question for the local model', key=key_prefix + '_question', max_chars=1000,
                placeholder='How is the chicken cooked? / How much protein is in each saved lunch?')
            submit = st.form_submit_button('Answer with evidence')
        if submit:
            try:
                with st.spinner('Retrieving evidence and asking the local model…'):
                    result = answer_question(root, question, request=request, plan=plan)
                st.session_state[answer_key] = dict(context=context, result=copy.deepcopy(result))
            except Exception:
                st.warning('A grounded answer could not be validated. Check the local model service and data setup. Your saved plan and previous answer are retained.')
        saved = st.session_state.get(answer_key)
        if not saved: return
        if saved['context'] != context:
            st.info('The recipes or saved plan changed. Ask again to use current evidence.')
            return
        result = saved['result']
        st.write(result['message'])
        for i, p in enumerate(result['claims'], 1):
            anchor = 'evidence-' + p['content_sha256'][:20]
            st.markdown(f'[{i}: supporting passage](#{anchor})')
            # Only a hex-derived identifier enters HTML. All source text is plain text.
            st.markdown(f'<span id="{anchor}"></span>', unsafe_allow_html=True)
            st.write(p['title'])
            st.caption(p['kind'].replace('_', ' ') + ' · ' + p['locator'])
            st.text(p['text'])
            if p['source_url']:
                st.link_button(f'Open inspiration article [{i}]' if p['kind']=='project_formulation' else f'Open article [{i}]',
                    browsable_url(p['source_url']), key=f'{key_prefix}_article_{i}')
                if p['kind']=='source_recipe':
                    st.link_button(f'Locate passage on source [{i}]', source_passage_url(p), key=f'{key_prefix}_source_passage_{i}')
                else:
                    st.caption('The passage above is project-authored. The inspiration article is not evidence for this adapted formulation.')
            else:
                st.caption('Computed locally from this validated saved plan; not an author-reported value.')
                with st.expander(f'Calculation inputs and nutrient references [{i}]'):
                    st.caption(p['provenance']['calculation'])
                    for j, food in enumerate(p['provenance']['inputs']):
                        st.write(food['label'], '·', food['input_g'], 'g input; per 100 g:', food['per_100g'])
                        st.link_button('Open nutrient reference', food['source_url'], key=f'{key_prefix}_nutrient_{i}_{j}')
        if result['evidence']['evidence_truncated']:
            st.caption('A bounded evidence snapshot was used. A missing answer is not proof the full database lacks it.')
        st.caption(result['disclaimer'])
        st.download_button('Download answer and evidence', json.dumps(result, ensure_ascii=False, indent=2),
            file_name='grounded-answer.json', mime='application/json', key=key_prefix + '_download', on_click='ignore')
