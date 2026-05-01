from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from accounts.models import User
from telegram_app.models import (
    Channel,
    ChannelPost,
    Chat,
    ChatParticipant,
    Comment,
    Enrollment,
    Follow,
    Group,
    GroupJoinRequest,
    Like,
    Message,
    Post,
    Profile,
    Reaction,
    Topic,
)


class Command(BaseCommand):
    help = "Seed telegram clone data with rich and varied dataset"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing app data before seeding")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            self._reset_seed_data()

        users, profiles = self._seed_users()
        self._seed_personal_posts(profiles)
        self._seed_direct_chats(users)
        self._seed_groups(users)
        self._seed_channels(users)

        self.stdout.write(self.style.SUCCESS("Seeded database with varied Telegram-like test data."))

    def _reset_seed_data(self):
        Reaction.objects.all().delete()
        Comment.objects.all().delete()
        Like.objects.all().delete()
        Message.objects.all().delete()
        GroupJoinRequest.objects.all().delete()
        Enrollment.objects.all().delete()
        ChatParticipant.objects.all().delete()
        Topic.objects.all().delete()
        ChannelPost.objects.all().delete()
        Post.objects.all().delete()
        Follow.objects.all().delete()
        Chat.objects.all().delete()
        Group.objects.all().delete()
        Channel.objects.all().delete()

    def _seed_users(self):
        users_data = [
            ("alice", "+992900000001", "Alice", "Stone", "Backend lead"),
            ("bob", "+992900000002", "Bob", "Ray", "DevOps and infra"),
            ("carol", "+992900000003", "Carol", "West", "Product manager"),
            ("dave", "+992900000004", "Dave", "North", "QA engineer"),
            ("eve", "+992900000005", "Eve", "Hart", "Designer"),
            ("frank", "+992900000006", "Frank", "Green", "Security analyst"),
            ("grace", "+992900000007", "Grace", "Hill", "Mobile developer"),
            ("heidi", "+992900000008", "Heidi", "Black", "Data analyst"),
        ]

        users = {}
        profiles = {}
        for username, phone, first_name, last_name, bio in users_data:
            user, _ = User.objects.get_or_create(phone_number=phone, defaults={"is_active": True})
            if user.has_usable_password():
                user.set_unusable_password()
                user.save(update_fields=["password"])

            profile, _ = Profile.objects.update_or_create(
                user=user,
                defaults={
                    "first_name": first_name,
                    "last_name": last_name,
                    "username": username,
                    "bio": bio,
                },
            )
            users[username] = user
            profiles[username] = profile
        return users, profiles

    def _seed_personal_posts(self, profiles):
        personal_posts = [
            ("alice", "Building scalable APIs with Django REST Framework."),
            ("bob", "Monitoring setup checklist for production."),
            ("carol", "How we prioritize product backlog this sprint."),
            ("dave", "API smoke testing strategy and edge-cases."),
        ]
        for username, description in personal_posts:
            Post.objects.get_or_create(profile=profiles[username], description=description)

    def _get_or_create_direct_chat(self, user_a, user_b):
        chat = (
            Chat.objects.annotate(total_participants=Count("participants", distinct=True))
            .filter(total_participants=2, participants=user_a)
            .filter(participants=user_b)
            .first()
        )
        if chat:
            return chat
        chat = Chat.objects.create()
        ChatParticipant.objects.get_or_create(chat=chat, user=user_a)
        ChatParticipant.objects.get_or_create(chat=chat, user=user_b)
        return chat

    def _seed_direct_chats(self, users):
        chat_data = [
            ("alice", "bob", [("alice", "Hi Bob, deploy is ready."), ("bob", "Great, checking logs now.")]),
            ("alice", "carol", [("carol", "Need ETA for API changes."), ("alice", "Will finish by evening.")]),
            ("bob", "dave", [("dave", "Found flaky test in CI."), ("bob", "Send stacktrace please.")]),
            ("eve", "grace", [("grace", "Can you share final UI kit?"), ("eve", "Uploading in 10 mins.")]),
        ]

        for user_a_key, user_b_key, messages in chat_data:
            chat = self._get_or_create_direct_chat(users[user_a_key], users[user_b_key])
            for sender_key, text in messages:
                Message.objects.get_or_create(
                    chat=chat,
                    sender=users[sender_key],
                    text=text,
                    defaults={"type": "text"},
                )

    def _seed_groups(self, users):
        # Public group
        public_group, _ = Group.objects.update_or_create(
            link="drf-learners",
            defaults={
                "name": "DRF Learners",
                "owner": users["alice"],
                "is_private": False,
                "description": "Group for backend discussions and code reviews",
            },
        )
        Enrollment.objects.update_or_create(
            user=users["alice"],
            group=public_group,
            defaults={"role": "owner", "status": "active"},
        )
        Enrollment.objects.update_or_create(
            user=users["bob"],
            group=public_group,
            defaults={"role": "admin", "status": "active"},
        )
        Enrollment.objects.update_or_create(
            user=users["carol"],
            group=public_group,
            defaults={"role": "member", "status": "active"},
        )
        Enrollment.objects.update_or_create(
            user=users["eve"],
            group=public_group,
            defaults={"role": "member", "status": "pending"},
        )
        Enrollment.objects.update_or_create(
            user=users["frank"],
            group=public_group,
            defaults={"role": "member", "status": "banned"},
        )

        backend_topic, _ = Topic.objects.get_or_create(group=public_group, title="Backend")
        devops_topic, _ = Topic.objects.get_or_create(group=public_group, title="DevOps")

        msg_backend, _ = Message.objects.get_or_create(
            topic=backend_topic,
            group=public_group,
            sender=users["alice"],
            text="Share your best DRF optimization tips.",
            defaults={"type": "text"},
        )
        Message.objects.get_or_create(
            topic=devops_topic,
            group=public_group,
            sender=users["bob"],
            text="Postgres backups are scheduled nightly.",
            defaults={"type": "text"},
        )
        Reaction.objects.get_or_create(user=users["carol"], message=msg_backend, react="🔥")
        Reaction.objects.get_or_create(user=users["dave"], message=msg_backend, react="👍")

        # Private group with request flow statuses
        private_group, _ = Group.objects.update_or_create(
            link="secret-core",
            defaults={
                "name": "Secret Core",
                "owner": users["bob"],
                "is_private": True,
                "description": "Private core team room",
            },
        )
        Enrollment.objects.update_or_create(
            user=users["bob"],
            group=private_group,
            defaults={"role": "owner", "status": "active"},
        )
        Enrollment.objects.update_or_create(
            user=users["alice"],
            group=private_group,
            defaults={"role": "admin", "status": "active"},
        )
        Enrollment.objects.update_or_create(
            user=users["dave"],
            group=private_group,
            defaults={"role": "member", "status": "active"},
        )

        # Keep join-request statuses varied and deterministic
        GroupJoinRequest.objects.filter(
            group=private_group,
            user__in=[users["carol"], users["eve"], users["frank"], users["grace"]],
        ).delete()

        GroupJoinRequest.objects.create(group=private_group, user=users["carol"], status="pending")
        GroupJoinRequest.objects.create(
            group=private_group,
            user=users["eve"],
            status="rejected",
            reviewed_by=users["alice"],
            review_comment="Not enough relevant context yet.",
            reviewed_at=timezone.now(),
        )
        GroupJoinRequest.objects.create(
            group=private_group,
            user=users["frank"],
            status="cancelled",
            review_comment="Request cancelled by user.",
            reviewed_at=timezone.now(),
        )
        GroupJoinRequest.objects.create(
            group=private_group,
            user=users["grace"],
            status="approved",
            reviewed_by=users["bob"],
            review_comment="Approved for mobile integration.",
            reviewed_at=timezone.now(),
        )
        Enrollment.objects.update_or_create(
            user=users["grace"],
            group=private_group,
            defaults={"role": "member", "status": "active"},
        )

    def _seed_channels(self, users):
        public_channel, _ = Channel.objects.update_or_create(
            title="Tech News",
            defaults={
                "owner": users["alice"],
                "description": "Daily tech and backend updates",
                "is_private": False,
            },
        )
        Follow.objects.update_or_create(
            user=users["alice"],
            channel=public_channel,
            defaults={"role": "owner"},
        )
        Follow.objects.update_or_create(
            user=users["bob"],
            channel=public_channel,
            defaults={"role": "subscriber"},
        )
        Follow.objects.update_or_create(
            user=users["dave"],
            channel=public_channel,
            defaults={"role": "subscriber"},
        )
        Follow.objects.update_or_create(
            user=users["heidi"],
            channel=public_channel,
            defaults={"role": "subscriber"},
        )

        post1, _ = ChannelPost.objects.get_or_create(
            channel=public_channel,
            description="Django 6.0 feature highlights are out.",
        )
        post2, _ = ChannelPost.objects.get_or_create(
            channel=public_channel,
            description="How we reduced API latency by 40%.",
        )
        Comment.objects.get_or_create(post=post1, user=users["bob"], comment="Great summary!")
        Comment.objects.get_or_create(post=post1, user=users["heidi"], comment="Very useful, thanks.")
        Like.objects.get_or_create(post=post1, user=users["dave"])
        Like.objects.get_or_create(post=post2, user=users["carol"])

        private_channel, _ = Channel.objects.update_or_create(
            title="Core Announcements",
            defaults={
                "owner": users["bob"],
                "description": "Private channel for core updates",
                "is_private": True,
            },
        )
        Follow.objects.update_or_create(
            user=users["bob"],
            channel=private_channel,
            defaults={"role": "owner"},
        )
        Follow.objects.update_or_create(
            user=users["alice"],
            channel=private_channel,
            defaults={"role": "admin"},
        )
        Follow.objects.update_or_create(
            user=users["grace"],
            channel=private_channel,
            defaults={"role": "subscriber"},
        )
        ChannelPost.objects.get_or_create(
            channel=private_channel,
            description="Core release freeze starts tomorrow 18:00.",
        )
