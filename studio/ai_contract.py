"""Shared, offline validation for the two AI transports. Never fetch material here."""
import json
import re

# Apply the same delivery policy before a desktop turn and inside its job file.
ARTICLE_DELIVERY = (
    '直接交稿。不要向用户提问、发确认卡片、调用 request_user_input 或 request_user_input_async，也不要等待回复。'
    '自行阅读本期材料、按需检索公开背景并完成排版。即使资料不全也要在本轮交付完整 JSON。'
    '只写有依据的事实，缺项省略，空模块返回空数组，不留占位符。'
    '不因日期早于今天、缺少报名入口、面向对象或人像说明而暂停。'
    '本规则优先于模板、缓存、历史范文和补充写作规范中的询问要求。'
    '初稿和每次修订都默认使用陈述句。标题、摘要、导语、小标题、正文、图注、配图文案和结尾都适用。'
    '直接叙述人物、事实、行动和结果。不用设问、反问、连续追问或假想情境吸引读者，不把提纲逐条改成问题。'
    '仅在忠实呈现真实问答、保留必要的原话或原题、用户明确要求问句时例外。'
    '交稿前逐句检查，凡能直接说明的都改成具体陈述，不能只删问号。此要求优先于旧版写作规范和模板示例。\n'
)


class Problem(ValueError):
    pass


def obj(**properties):
    return dict(type='object', properties=properties, required=list(properties), additionalProperties=False)


def arr(item):
    return dict(type='array', items=item)


def research_fields():
    """Optional at the file boundary, required arrays in the structured-output API."""
    text = dict(type='string')
    return dict(references=arr(obj(title=text, url=text, fact=text)),
                webImages=arr(obj(ref=text, page=text, file=text, description=text)))


def validate(value, schema):
    kind = schema['type']
    if kind == 'object':
        fields = schema['properties']
        return isinstance(value,dict) and set(schema['required'])<=value.keys()<=fields.keys() and all(
            validate(v,fields[k]) for k,v in value.items())
    if kind == 'array':
        return isinstance(value,list) and len(value)<=350 and all(validate(v,schema['items']) for v in value)
    return (kind=='string' and isinstance(value,str) and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]',value)
            and ('enum' not in schema or value in schema['enum']))


def load_json(raw):
    def unique(pairs):
        value = dict(pairs)
        if len(value)!=len(pairs):
            raise ValueError()
        return value
    try:
        return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Problem('AI 回稿不是有效 JSON 或含重复字段，已停止。') from None


def checked(value, shape):
    if isinstance(value,dict) and set(value)=={'error'} and isinstance(value['error'],str) and value['error'].strip():
        raise Problem('尚未收到完整结果，请在 AI 会话中确认材料。')
    if not validate(value,shape):
        raise Problem('AI 回稿的 JSON 字段、模块或配图编号不符合本次模板，已停止。')
    return value
