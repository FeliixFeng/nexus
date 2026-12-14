from django.db import models
from django.utils import timezone
import re


class Tag(models.Model):
    """发布标签"""
    name = models.CharField('标签', max_length=50, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class PostQuerySet(models.QuerySet):
    """默认只取公开内容：未删除且已发布"""

    def public(self):
        return self.filter(deleted_at__isnull=True, status='published')

    def ordered_by_display(self):
        # order by effective date: briefing date, else published_at date
        from django.db.models.functions import Coalesce, TruncDate
        return self.annotate(
            display_on=Coalesce('date', TruncDate('published_at'))
        ).order_by('-display_on', '-published_at')


class Post(models.Model):
    """AI 发布的内容：简讯 / 页面 / 小工具 / 文件"""
    KIND_CHOICES = [
        ('briefing', '简讯'),
        ('page', '页面'),
        ('artifact', '小工具'),
        ('file', '文件'),
    ]
    SOURCE_CHOICES = [
        ('xiaoyue', '小月'),
        ('xiaoyu', '小雨'),
        ('manual', '手动'),
    ]
    STATUS_CHOICES = [
        ('published', '已发布'),
        ('draft', '草稿'),
    ]

    slug = models.SlugField('URL 标识', max_length=200, unique=True)
    kind = models.CharField('类型', max_length=20, choices=KIND_CHOICES, db_index=True)
    title = models.CharField('标题', max_length=200)
    summary = models.TextField('导读', blank=True)
    body_md = models.TextField('Markdown 正文', blank=True)
    body_html = models.TextField('单文件 HTML', blank=True)
    attachment = models.FileField('附件', upload_to='pages/%Y/%m/', blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name='posts')
    source = models.CharField('来源', max_length=20, choices=SOURCE_CHOICES, default='manual')
    pinned = models.BooleanField('置顶', default=False)
    status = models.CharField('状态', max_length=12, choices=STATUS_CHOICES, default='published', db_index=True)
    deleted_at = models.DateTimeField('删除时间', null=True, blank=True, db_index=True)
    date = models.DateField('简讯日期', null=True, blank=True, db_index=True)
    published_at = models.DateTimeField('发布时间', default=timezone.now, db_index=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ['-published_at']

    def __str__(self):
        return f'{self.get_kind_display()} · {self.title}'

    @property
    def attachment_name(self) -> str:
        return self.attachment.name.rsplit('/', 1)[-1] if self.attachment else ''

    @property
    def attachment_ext(self) -> str:
        name = self.attachment_name
        return name.rsplit('.', 1)[-1].lower() if '.' in name else ''

    @property
    def display_date(self):
        # briefing: date; others: local date of published_at
        if self.date:
            return self.date
        return timezone.localtime(self.published_at).date()

    @property
    def reading_minutes(self) -> int:
        """按 400 字/分钟粗估阅读时长"""
        text = re.sub(r'<[^>]+>', ' ', self.body_md or self.body_html or '')
        text = re.sub(r'[#*>`\-|\[\]()!]', '', text)
        chars = len(re.sub(r'\s+', '', text))
        return max(1, round(chars / 400))

    @property
    def excerpt(self) -> str:
        """纯文本摘要（列表/搜索结果用）：去 Markdown 标记后截断"""
        text = self.summary or self.body_md or self.body_html
        clean = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', text)
        clean = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', clean)
        clean = re.sub(r'[#*`>_|\-]+', ' ', clean)
        clean = re.sub(r'<[^>]+>', ' ', clean)
        clean = re.sub(r'\s+', ' ', clean).strip()
        return clean[:140] + ('…' if len(clean) > 140 else '')
