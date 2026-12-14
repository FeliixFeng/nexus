from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from pages.models import Post


class Command(BaseCommand):
    help = '清理 media 中未被任何内容引用的孤儿文件（默认只报告，加 --delete 真删）'

    def add_arguments(self, parser):
        parser.add_argument('--delete', action='store_true', help='真正删除（默认 dry-run）')

    def handle(self, *args, **options):
        root = Path(settings.MEDIA_ROOT)
        if not root.is_dir():
            self.stdout.write('media 目录不存在：' + str(root))
            return

        texts = []
        for post in Post.objects.all():
            texts.append((post.body_md or '') + (post.body_html or ''))
            if post.attachment:
                texts.append(post.attachment.name or '')

        orphans = []
        for path in sorted(root.rglob('*')):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if any(rel in text for text in texts):
                continue
            orphans.append((path, rel))

        for path, rel in orphans:
            if options['delete']:
                path.unlink()
                self.stdout.write('deleted ' + rel)
            else:
                self.stdout.write('orphan  ' + rel)

        self.stdout.write(
            '共 %d 个孤儿文件（%s）' % (len(orphans), '已删除' if options['delete'] else 'dry-run')
        )
