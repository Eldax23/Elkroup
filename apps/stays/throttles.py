from apps.users.throttles import HourlyThrottle


# the other side gets a notification for each request and action , so nobody can flood him
# the refused ones are counted too
class SendRequestThrottle(HourlyThrottle):
    limit = 30

    def get_subject(self , request):
        return request.user.pk


# all the actions together , in all the stays of the user
class StayActionThrottle(HourlyThrottle):
    limit = 60

    def get_subject(self , request):
        return request.user.pk
