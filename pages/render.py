"""Markdown 渲染 + 白名单清洗（AI 发布内容可能带原始 HTML）"""
import re

import bleach
import markdown as md

ALLOWED_TAGS = [
    'p', 'br', 'hr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'strong', 'em', 'del', 'code', 'pre', 'blockquote',
    'ul', 'ol', 'li', 'dl', 'dt', 'dd',
    'div', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'a', 'img', 'span', 'sup', 'sub',
]
ALLOWED_ATTRIBUTES = {
    'a': ['href', 'title'],
    'img': ['src', 'alt', 'title'],
    'code': ['class'],
    'span': ['class'],
    'div': ['class'],
    'th': ['align'],
    'td': ['align'],
}
ALLOWED_PROTOCOLS = ['http', 'https', 'mailto']


def render_markdown(text: str) -> str:
    if not text:
        return ''
    html = md.markdown(
        text,
        extensions=['fenced_code', 'tables', 'nl2br', 'sane_lists'],
    )
    # 宽表格包一层可横向滚动容器，手机上不撑破页面
    html = html.replace('<table>', '<div class="pg-table-wrap"><table>')
    html = html.replace('</table>', '</table></div>')
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )
