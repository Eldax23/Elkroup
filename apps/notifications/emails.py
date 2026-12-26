import logging
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils.dateformat import format as format_date

from .throttles import NotificationEmailThrottle

logger = logging.getLogger(__name__)

# a slow mail server shouldn't keep the user waiting for the response
# the emails that are still waiting are lost if the server is killed , but their notifications are saved
pool = ThreadPoolExecutor(max_workers=2 , thread_name_prefix='notification-emails')

# only the important kinds , the others are only shown in the app
# they don't have the usernames or anything that the other side wrote , because it could look like a real link
EMAILS = {
    'request_received': (
        'You have a new sitting request',
        'An owner asked you to take care of their pets from {start} to {end}.\nThe request expires if you don\'t answer it in time.',
    ),
    'request_accepted': (
        'Your sitting request was accepted',
        'The sitter accepted to take care of your pets from {start} to {end}.\nDon\'t forget to confirm the handover when they take them.',
    ),
    'request_declined': (
        'Your sitting request was declined',
        'The sitter can\'t take care of your pets from {start} to {end}.\nYou can ask another sitter.',
    ),
    'request_cancelled': (
        'A sitting request was cancelled',
        'The request from {start} to {end} was cancelled by the other side.',
    ),
    'problem_reported': (
        'A problem was reported in your stay',
        'The other side reported a problem in the stay from {start} to {end} , or deleted their account during it.\nAn admin will check it.',
    ),
    'problem_closed': (
        'The problem in your stay was closed',
        'An admin closed the problem in the stay from {start} to {end}.',
    ),
}


def send_notification_email(notification):
    user , stay = notification.user , notification.sitting_request
    # someone could have registered with an email that isn't his
    if notification.kind not in EMAILS or not user.is_active or not user.email_verified:
        return

    subject , text = EMAILS[notification.kind]
    text = text.format(start=format_date(stay.start_date , 'j F Y') , end=format_date(stay.end_date , 'j F Y'))
    body = f'Hi,\n\n{text}\n\nOpen the request:\n{settings.FRONTEND_URL}/requests/{stay.pk}'
    # everything is ready before the background starts , so it doesn't need the database
    details = (user.pk , notification.actor_id , notification.kind , user.email , subject , body)
    transaction.on_commit(lambda: pool.submit(deliver , *details))


def deliver(user_id , actor_id , kind , email , subject , body):
    try:
        if not NotificationEmailThrottle().allow_email(user_id , actor_id , kind):
            logger.warning('skipped the %s email to user %s , there were too many' , kind , user_id)
            return
        send_mail(subject , body , None , [email])
    except Exception:
        logger.exception('could not send a notification email to user %s' , user_id)
