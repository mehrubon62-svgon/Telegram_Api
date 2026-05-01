from django.conf import settings
from django.db import models
from django.db.models import Q


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Profile(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    bio = models.TextField(blank=True)
    username = models.CharField(max_length=120, unique=True)
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)


class Chat(TimeStampedModel):
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, through="ChatParticipant", related_name="direct_chats")


class ChatParticipant(TimeStampedModel):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="chat_participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_participations")

    class Meta:
        unique_together = ("chat", "user")


class Group(TimeStampedModel):
    name = models.CharField(max_length=255)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_groups")
    is_private = models.BooleanField(default=False)
    description = models.TextField(blank=True)
    avatar = models.ImageField(upload_to="groups/", null=True, blank=True)
    link = models.CharField(max_length=255, unique=True, blank=True)
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Enrollment", related_name="joined_groups")


class Enrollment(TimeStampedModel):
    ROLE_CHOICES = (("owner", "Owner"), ("admin", "Admin"), ("member", "Member"))
    STATUS_CHOICES = (("active", "Active"), ("pending", "Pending"), ("banned", "Banned"))

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_memberships")
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="member")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="active")

    class Meta:
        unique_together = ("user", "group")


class GroupJoinRequest(TimeStampedModel):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("cancelled", "Cancelled"),
    )

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="join_requests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_join_requests")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_group_join_requests",
    )
    review_comment = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["group", "user"],
                condition=Q(status="pending"),
                name="uniq_pending_group_join_request",
            ),
        ]


class Topic(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="topics")
    title = models.CharField(max_length=255)


class Channel(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_channels")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    avatar = models.ImageField(upload_to="channels/", null=True, blank=True)
    is_private = models.BooleanField(default=False)
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Follow", related_name="subscribed_channels")


class Follow(TimeStampedModel):
    ROLE_CHOICES = (("owner", "Owner"), ("admin", "Admin"), ("subscriber", "Subscriber"))

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="channel_follows")
    channel = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name="followers")
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, default="subscriber")

    class Meta:
        unique_together = ("user", "channel")


class BasePost(TimeStampedModel):
    file = models.FileField(upload_to="posts/", null=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        abstract = True


class Post(BasePost):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="posts")


class ChannelPost(BasePost):
    channel = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name="posts")


class Comment(TimeStampedModel):
    post = models.ForeignKey(ChannelPost, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    comment = models.TextField()


class Like(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="likes")
    post = models.ForeignKey(ChannelPost, on_delete=models.CASCADE, related_name="likes")

    class Meta:
        unique_together = ("user", "post")


class Message(TimeStampedModel):
    TYPE_CHOICES = (("text", "Text"), ("file", "File"))

    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="messages")
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages", null=True, blank=True)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="messages", null=True, blank=True)
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="messages", null=True, blank=True)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default="text")
    text = models.TextField(blank=True)
    file = models.FileField(upload_to="messages/", null=True, blank=True)


class Reaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reactions")
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="reactions")
    react = models.CharField(max_length=32)

    class Meta:
        unique_together = ("user", "message", "react")
