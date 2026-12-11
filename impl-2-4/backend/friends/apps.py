from django.apps import AppConfig


class FriendsConfig(AppConfig):
    name = "friends"

    def ready(self):
        from common import hooks, reports
        from friends import report_targets
        from friends.relations import on_user_blocked

        hooks.register(hooks.USER_BLOCKED, on_user_blocked)
        for target_type, resolver in report_targets.RESOLVERS.items():
            reports.register(target_type, resolver)
