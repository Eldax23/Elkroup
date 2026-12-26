from apps.users.throttles import HourlyThrottle


# how many emails one user can cause for another , the rest are only shown in the app
# counted for each pair , so nobody can use up the emails that others cause
# all the deleted accounts are counted as one , because each of them can stop many requests at once
class NotificationEmailThrottle(HourlyThrottle):
    limit = 10

    def allow_email(self , user_id , actor_id , kind):
        # only the admins close problems
        if kind == 'problem_closed':
            return True
        # counted alone , so many requests can't stop the email about a problem
        group = 'problems' if kind == 'problem_reported' else 'requests'
        return self.allow_request((user_id , actor_id or 'deleted' , group) , None)

    def get_subject(self , parts):
        return '|'.join(str(part) for part in parts)
