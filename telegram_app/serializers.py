from rest_framework import serializers

from .models import *


# ──────────────────────────────────────────────────────────────────────────────
#  Mini / Nested serializers
# ──────────────────────────────────────────────────────────────────────────────

class ProfileMiniSerializer(serializers.ModelSerializer):
    """Компактный профиль — для встраивания в другие сериализаторы."""
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        # Только то, что пользователь видит в Telegram (имя, юзернейм, аватарка)
        fields = ["first_name", "last_name", "username", "avatar"]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None


# ──────────────────────────────────────────────────────────────────────────────
#  Profile
# ──────────────────────────────────────────────────────────────────────────────

class ProfileSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        # id/user — технические поля, пользователь их не видит в Telegram
        fields = [
            "first_name",
            "last_name",
            "birth_date",
            "bio",
            "username",
            "avatar",
        ]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None


class PublicProfileSerializer(serializers.ModelSerializer):
    """Публичный профиль другого пользователя — как в Telegram при нажатии на имя."""
    avatar = serializers.SerializerMethodField()
    posts_count = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "first_name",
            "last_name",
            "username",
            "bio",
            "avatar",
            "posts_count",
        ]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None

    def get_posts_count(self, obj):
        return obj.posts.count()


# ──────────────────────────────────────────────────────────────────────────────
#  Post
# ──────────────────────────────────────────────────────────────────────────────

class PostSerializer(serializers.ModelSerializer):
    file = serializers.SerializerMethodField()

    class Meta:
        model = Post
        # profile — внутренний FK, пользователю не нужен
        fields = ["file", "description", "created_at"]
        read_only_fields = ["created_at"]

    def get_file(self, obj):
        request = self.context.get("request")
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
        return None


# ──────────────────────────────────────────────────────────────────────────────
#  Message
# ──────────────────────────────────────────────────────────────────────────────

class MessageDetailSerializer(serializers.ModelSerializer):
    """Сообщение с именем и аватаркой отправителя — как в чате Telegram."""
    sender_name = serializers.SerializerMethodField()
    sender_avatar = serializers.SerializerMethodField()
    file = serializers.SerializerMethodField()

    class Meta:
        model = Message
        # Убраны: id, sender (FK), chat, group, topic — пользователь их не видит
        fields = [
            "sender_name",
            "sender_avatar",
            "type",
            "text",
            "file",
            "created_at",
        ]

    def get_sender_name(self, obj):
        try:
            p = obj.sender.profile
            return f"{p.first_name} {p.last_name}".strip() or p.username
        except Exception:
            return str(obj.sender.phone_number)

    def get_sender_avatar(self, obj):
        request = self.context.get("request")
        try:
            p = obj.sender.profile
            if p.avatar and request:
                return request.build_absolute_uri(p.avatar.url)
        except Exception:
            pass
        return None

    def get_file(self, obj):
        request = self.context.get("request")
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
        return None


class MessageCreateSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=["text", "file"], default="text")
    text = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField(required=False, allow_null=True)

    def validate(self, attrs):
        msg_type = attrs.get("type", "text")
        text = attrs.get("text", "")
        file_obj = attrs.get("file")

        if msg_type == "text" and not text.strip():
            raise serializers.ValidationError("Text message must contain text")
        if msg_type == "file" and not file_obj:
            raise serializers.ValidationError("File message must contain file")
        return attrs


# ──────────────────────────────────────────────────────────────────────────────
#  Chat
# ──────────────────────────────────────────────────────────────────────────────

class ChatListSerializer(serializers.ModelSerializer):
    """
    Список чатов в стиле Telegram:
    - peer — профиль собеседника (имя, аватарка)
    - last_message — последнее сообщение (текст, время, отправитель)
    """
    peer = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Chat
        # id чата — нужен фронтенду для навигации, остальное убрано
        fields = ["id", "peer", "last_message", "created_at"]

    def get_peer(self, obj):
        request = self.context.get("request")
        me = request.user if request else None
        other = obj.chat_participants.exclude(user=me).select_related("user").first()
        if not other:
            return None
        try:
            profile = other.user.profile
        except Exception:
            return {
                "first_name": str(other.user.phone_number),
                "last_name": "",
                "username": None,
                "avatar": None,
            }
        return ProfileMiniSerializer(profile, context=self.context).data

    def get_last_message(self, obj):
        msg = obj.messages.order_by("-created_at").first()
        if not msg:
            return None
        try:
            p = msg.sender.profile
            sender_name = f"{p.first_name} {p.last_name}".strip() or p.username
        except Exception:
            sender_name = str(msg.sender.phone_number)
        return {
            "sender_name": sender_name,
            "type": msg.type,
            "text": msg.text if msg.type == "text" else "📎 Файл",
            "created_at": msg.created_at,
        }


class DirectChatCreateSerializer(serializers.Serializer):
    peer_user_id = serializers.IntegerField(min_value=1)


# ──────────────────────────────────────────────────────────────────────────────
#  Group
# ──────────────────────────────────────────────────────────────────────────────

class GroupSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = Group
        # owner (FK id) убран — не нужен пользователю
        fields = ["id", "name", "is_private", "description", "avatar", "link", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None


class GroupDetailSerializer(serializers.ModelSerializer):
    """Детальная информация о группе: аватарка, кол-во участников, профиль владельца."""
    avatar = serializers.SerializerMethodField()
    members_count = serializers.SerializerMethodField()
    owner_profile = serializers.SerializerMethodField()
    is_member = serializers.SerializerMethodField()
    user_role = serializers.SerializerMethodField()

    class Meta:
        model = Group
        fields = [
            "id",
            "name",
            "owner_profile",
            "is_private",
            "description",
            "avatar",
            "link",
            "members_count",
            "is_member",
            "user_role",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None

    def get_members_count(self, obj):
        return obj.memberships.filter(status="active").count()

    def get_owner_profile(self, obj):
        try:
            profile = obj.owner.profile
        except Exception:
            return None
        return ProfileMiniSerializer(profile, context=self.context).data

    def get_is_member(self, obj):
        request = self.context.get("request")
        if not request:
            return False
        user = request.user
        if obj.owner_id == user.id:
            return True
        return obj.memberships.filter(user=user, status="active").exists()

    def get_user_role(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        user = request.user
        if obj.owner_id == user.id:
            return "owner"
        membership = obj.memberships.filter(user=user, status="active").first()
        return membership.role if membership else None


class EnrollmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Enrollment
        # user/group FK id убраем — технические поля
        fields = ["id", "role", "status", "created_at"]
        read_only_fields = ["id", "created_at"]


class GroupMemberDetailSerializer(serializers.ModelSerializer):
    """Участник группы с его профилем (имя, аватарка) — как в списке участников Telegram."""
    user_profile = serializers.SerializerMethodField()

    class Meta:
        model = Enrollment
        # Убраны: user (FK id), group (FK id)
        fields = ["user_profile", "role", "status", "created_at"]
        read_only_fields = ["created_at"]

    def get_user_profile(self, obj):
        try:
            profile = obj.user.profile
        except Exception:
            return {
                "first_name": str(obj.user.phone_number),
                "last_name": "",
                "username": None,
                "avatar": None,
            }
        return ProfileMiniSerializer(profile, context=self.context).data


class GroupMemberAddSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)
    role = serializers.ChoiceField(choices=["admin", "member"], default="member")


class GroupMemberUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["owner", "admin", "member"], required=False)
    status = serializers.ChoiceField(choices=["active", "pending", "banned"], required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("At least one field is required")
        return attrs


class GroupJoinRequestSerializer(serializers.ModelSerializer):
    group_name = serializers.SerializerMethodField()

    class Meta:
        model = GroupJoinRequest
        # Убраны FK id (group, user, reviewed_by) — показываем имя группы вместо id
        fields = [
            "id",
            "group_name",
            "status",
            "review_comment",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "group_name",
            "status",
            "reviewed_at",
            "created_at",
        ]

    def get_group_name(self, obj):
        return obj.group.name


class GroupJoinRequestReviewSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject"])
    review_comment = serializers.CharField(required=False, allow_blank=True)


class TopicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Topic
        # group FK убран — клиент и так знает в какой группе
        fields = ["id", "title"]
        read_only_fields = ["id"]


class TopicCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)


# ──────────────────────────────────────────────────────────────────────────────
#  Channel
# ──────────────────────────────────────────────────────────────────────────────

class ChannelSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = Channel
        # owner FK убран
        fields = ["id", "title", "description", "avatar", "is_private", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None


class ChannelDetailSerializer(serializers.ModelSerializer):
    """Детальная информация о канале — как при открытии канала в Telegram."""
    avatar = serializers.SerializerMethodField()
    followers_count = serializers.SerializerMethodField()
    owner_profile = serializers.SerializerMethodField()
    is_following = serializers.SerializerMethodField()
    user_role = serializers.SerializerMethodField()
    posts_count = serializers.SerializerMethodField()

    class Meta:
        model = Channel
        fields = [
            "id",
            "owner_profile",
            "title",
            "description",
            "avatar",
            "is_private",
            "followers_count",
            "posts_count",
            "is_following",
            "user_role",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_avatar(self, obj):
        request = self.context.get("request")
        if obj.avatar and request:
            return request.build_absolute_uri(obj.avatar.url)
        return None

    def get_followers_count(self, obj):
        return obj.followers.count()

    def get_posts_count(self, obj):
        return obj.posts.count()

    def get_owner_profile(self, obj):
        try:
            profile = obj.owner.profile
        except Exception:
            return None
        return ProfileMiniSerializer(profile, context=self.context).data

    def get_is_following(self, obj):
        request = self.context.get("request")
        if not request:
            return False
        return obj.followers.filter(user=request.user).exists()

    def get_user_role(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        follow = obj.followers.filter(user=request.user).first()
        return follow.role if follow else None


class FollowSerializer(serializers.ModelSerializer):
    class Meta:
        model = Follow
        # user/channel FK убраны
        fields = ["role", "created_at"]
        read_only_fields = ["created_at"]


class ChannelFollowerDetailSerializer(serializers.ModelSerializer):
    """Подписчик канала с профилем — для списка подписчиков."""
    user_profile = serializers.SerializerMethodField()

    class Meta:
        model = Follow
        # Убраны: user, channel FK id
        fields = ["user_profile", "role", "created_at"]
        read_only_fields = ["created_at"]

    def get_user_profile(self, obj):
        try:
            profile = obj.user.profile
        except Exception:
            return {
                "first_name": str(obj.user.phone_number),
                "last_name": "",
                "username": None,
                "avatar": None,
            }
        return ProfileMiniSerializer(profile, context=self.context).data


# ──────────────────────────────────────────────────────────────────────────────
#  Channel Post / Comment / Like
# ──────────────────────────────────────────────────────────────────────────────

class ChannelPostSerializer(serializers.ModelSerializer):
    file = serializers.SerializerMethodField()
    likes_count = serializers.SerializerMethodField()
    comments_count = serializers.SerializerMethodField()

    class Meta:
        model = ChannelPost
        # channel FK убран
        fields = ["id", "file", "description", "likes_count", "comments_count", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_file(self, obj):
        request = self.context.get("request")
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
        return None

    def get_likes_count(self, obj):
        return obj.likes.count()

    def get_comments_count(self, obj):
        return obj.comments.count()


class ChannelPostCreateSerializer(serializers.Serializer):
    description = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField(required=False, allow_null=True)


class CommentSerializer(serializers.ModelSerializer):
    user_profile = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        # post/user FK убраны
        fields = ["user_profile", "comment", "created_at"]
        read_only_fields = ["created_at"]

    def get_user_profile(self, obj):
        try:
            profile = obj.user.profile
        except Exception:
            return None
        return ProfileMiniSerializer(profile, context=self.context).data


class CommentCreateSerializer(serializers.Serializer):
    comment = serializers.CharField()


class LikeSerializer(serializers.ModelSerializer):
    user_profile = serializers.SerializerMethodField()

    class Meta:
        model = Like
        # user/post FK убраны
        fields = ["user_profile", "created_at"]
        read_only_fields = ["created_at"]

    def get_user_profile(self, obj):
        try:
            profile = obj.user.profile
        except Exception:
            return {"first_name": str(obj.user.phone_number), "username": None, "avatar": None}
        return ProfileMiniSerializer(profile, context=self.context).data


# ──────────────────────────────────────────────────────────────────────────────
#  Reaction
# ──────────────────────────────────────────────────────────────────────────────

class ReactionSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = Reaction
        # user/message FK убраны
        fields = ["sender_name", "react"]

    def get_sender_name(self, obj):
        try:
            p = obj.user.profile
            return f"{p.first_name} {p.last_name}".strip() or p.username
        except Exception:
            return str(obj.user.phone_number)


class ReactionCreateSerializer(serializers.Serializer):
    react = serializers.CharField(max_length=32)
