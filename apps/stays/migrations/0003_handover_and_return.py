from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations, models
from django.utils import timezone

CAIRO = ZoneInfo('Africa/Cairo')
SIDES = [('owner', 'Owner'), ('sitter', 'Sitter')]
STATUSES = [
    ('pending', 'Pending'), ('accepted', 'Accepted'), ('declined', 'Declined'), ('cancelled', 'Cancelled'), ('disputed', 'Disputed'),
    ('expired', 'Expired'), ('missed', 'Missed'), ('in_progress', 'In Progress'), ('returned', 'Returned'),
]


def midnight(date):
    return datetime.combine(date, time(), CAIRO)


# nobody could confirm anything in the old stays , so they shouldn't show as missed
def fill_old_stays(apps, schema_editor):
    SittingRequest = apps.get_model('stays', 'SittingRequest')
    today = timezone.localdate(timezone=CAIRO)
    for stay in SittingRequest.objects.filter(status='ended'):
        stay.status = 'accepted'
        stay.handed_over_at = midnight(stay.start_date)
        stay.owner_confirmed_return_at = stay.returned_at = midnight(stay.ended_on or stay.end_date)
        stay.save()
    for stay in SittingRequest.objects.filter(status='accepted', handed_over_at=None, start_date__lt=today):
        stay.handed_over_at = midnight(stay.start_date)
        if stay.end_date < today:
            stay.returned_at = midnight(stay.end_date + timedelta(days=1))
        stay.save()


class Migration(migrations.Migration):

    dependencies = [
        ('stays', '0002_keep_history'),
    ]

    operations = [
        migrations.AlterField(
            model_name='sittingrequest',
            name='status',
            field=models.CharField(choices=STATUSES, default='pending', max_length=20),
        ),
        *[
            migrations.AddField(model_name='sittingrequest', name=name, field=models.DateTimeField(blank=True, null=True))
            for name in ('owner_confirmed_handover_at', 'sitter_confirmed_handover_at', 'handed_over_at'
                         , 'owner_confirmed_return_at', 'sitter_confirmed_return_at', 'returned_at', 'disputed_at')
        ],
        migrations.AddField(
            model_name='sittingrequest',
            name='disputed_by',
            field=models.CharField(blank=True, choices=SIDES, max_length=10, null=True),
        ),
        migrations.AddField(
            model_name='sittingrequest',
            name='dispute_reason',
            field=models.TextField(blank=True, max_length=2000),
        ),
        migrations.RunPython(fill_old_stays, migrations.RunPython.noop),
        migrations.RemoveField(model_name='sittingrequest', name='ended_on'),
    ]
