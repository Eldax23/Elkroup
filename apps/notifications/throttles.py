from apps.users.throttles import HourlyThrottle


# how many emails one user can cause for another , the rest are only shown in the app
# counted for each pair , so nobody can use up the emails that others cause
class NotificationEmailThrottle(HourlyThrottle):
    limit = 10

    def allow_email(self , user_id , actor_id):
        return self.allow_request((user_id , actor_id) , None)

    def get_subject(self , pair):
        return f'{pair[0]}|{pair[1]}'
