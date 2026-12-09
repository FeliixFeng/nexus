from django.db import migrations


class Migration(migrations.Migration):
    """rss app 已于 2026-12-09 删除，这里清掉残留表与元数据。

    数据不保留（用户已拍板），因此不可回滚；reverse 为 noop。
    """

    dependencies = [
        ('pages', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                'DROP TABLE IF EXISTS rss_feeditem',
                'DROP TABLE IF EXISTS rss_dailybrief',
                'DROP TABLE IF EXISTS rss_pullcursor',
                "DELETE FROM django_migrations WHERE app = 'rss'",
                # 先清依赖 content_type 的行（SQLite 下不会自动级联）
                "DELETE FROM auth_permission WHERE content_type_id IN "
                "(SELECT id FROM django_content_type WHERE app_label = 'rss')",
                "UPDATE django_admin_log SET content_type_id = NULL WHERE content_type_id IN "
                "(SELECT id FROM django_content_type WHERE app_label = 'rss')",
                "DELETE FROM django_content_type WHERE app_label = 'rss'",
            ],
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
