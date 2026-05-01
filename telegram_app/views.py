import uuid
from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Max, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import *
from .permissions import is_channel_admin, is_channel_follower, is_chat_participant, is_group_admin, is_group_member
from .serializers import *

User = get_user_model()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"detail": message}, status=code)

def _group_or_404(group_id):
    return get_object_or_404(Group, id=group_id)

def _channel_or_404(channel_id):
    return get_object_or_404(Channel, id=channel_id)

def _topic_or_404(group_id, topic_id):
    topic = get_object_or_404(Topic.objects.select_related("group"), id=topic_id)
    return topic if topic.group_id == group_id else None

def _channel_post_or_404(channel_id, post_id):
    post = get_object_or_404(ChannelPost.objects.select_related("channel"), id=post_id)
    return post if post.channel_id == channel_id else None

def _can_access_group(user, group):
    return not group.is_private or is_group_member(user, group)

def _can_access_channel(user, channel):
    return not channel.is_private or is_channel_follower(user, channel)

def _ensure_group_link(group):
    if group.link:
        return
    base = slugify(group.name) or f"group-{uuid.uuid4().hex[:8]}"
    candidate = base
    index = 1
    while Group.objects.filter(link=candidate).exists():
        index += 1
        candidate = f"{base}-{index}"
    group.link = candidate
    group.save(update_fields=["link"])

def _my_groups_qs(user):
    return Group.objects.filter(
        Q(owner=user) | Q(memberships__user=user, memberships__status="active")
    ).distinct().order_by("-created_at")

def _my_channels_qs(user):
    return Channel.objects.filter(
        Q(owner=user) | Q(followers__user=user)
    ).distinct().order_by("-created_at")

def _my_chats_qs(user):
    return Chat.objects.filter(chat_participants__user=user).distinct().order_by("-created_at")

def _can_access_message(user, message):
    if message.chat and is_chat_participant(user, message.chat):
        return True
    if message.topic and is_group_member(user, message.topic.group):
        return True
    if message.group and is_group_member(user, message.group):
        return True
    return False

def _build_avatar_url(request, image_field):
    if image_field and request:
        return request.build_absolute_uri(image_field.url)
    return None


# ── Me: Overview ──────────────────────────────────────────────────────────────

class MeOverviewView(APIView):
    """Текущий пользователь: профиль, группы, каналы, чаты."""
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(responses={200: "Me overview"})
    def get(self, request):
        user = request.user
        profile = Profile.objects.filter(user=user).first()
        return Response({
            "phone_number": user.phone_number,
            "profile": ProfileSerializer(profile, context={"request": request}).data if profile else None,
            "groups": GroupSerializer(_my_groups_qs(user), many=True, context={"request": request}).data,
            "channels": ChannelSerializer(_my_channels_qs(user), many=True, context={"request": request}).data,
            "chats": ChatListSerializer(_my_chats_qs(user), many=True, context={"request": request}).data,
        })


# ── Me: Profile ───────────────────────────────────────────────────────────────

class MeProfileView(APIView):
    """Профиль текущего пользователя: получение, создание, обновление."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = Profile.objects.filter(user=request.user).first()
        if not profile:
            return _error("Profile not found", status.HTTP_404_NOT_FOUND)
        return Response(ProfileSerializer(profile, context={"request": request}).data)

    def post(self, request):
        if Profile.objects.filter(user=request.user).exists():
            return _error("Profile already exists")
        serializer = ProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save(user=request.user)
        return Response(ProfileSerializer(profile, context={"request": request}).data, status=status.HTTP_201_CREATED)

    def patch(self, request):
        profile = Profile.objects.filter(user=request.user).first()
        if not profile:
            return _error("Profile not found", status.HTTP_404_NOT_FOUND)
        serializer = ProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(ProfileSerializer(profile, context={"request": request}).data)


# ── Me: Groups / Channels / Chats ─────────────────────────────────────────────

class MeGroupsView(APIView):
    """Группы текущего пользователя."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(GroupSerializer(_my_groups_qs(request.user), many=True, context={"request": request}).data)


class MeChannelsView(APIView):
    """Каналы текущего пользователя."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ChannelSerializer(_my_channels_qs(request.user), many=True, context={"request": request}).data)


class MeChatsView(APIView):
    """Личные чаты текущего пользователя."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ChatListSerializer(_my_chats_qs(request.user), many=True, context={"request": request}).data)


class MeGroupMembershipsView(APIView):
    """Членства пользователя в группах."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        memberships = Enrollment.objects.filter(user=request.user).select_related("group").order_by("-created_at")
        return Response(EnrollmentSerializer(memberships, many=True).data)


class MeGroupJoinRequestsView(APIView):
    """Исходящие заявки пользователя в приватные группы."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = GroupJoinRequest.objects.filter(user=request.user).select_related("group", "reviewed_by").order_by("-created_at")
        return Response(GroupJoinRequestSerializer(qs, many=True).data)


class MeChannelSubscriptionsView(APIView):
    """Подписки пользователя на каналы."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        subs = Follow.objects.filter(user=request.user).select_related("channel").order_by("-created_at")
        return Response(FollowSerializer(subs, many=True).data)


# ── Me: Posts ─────────────────────────────────────────────────────────────────

class MyPostsView(APIView):
    """Посты текущего пользователя."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = Profile.objects.filter(user=request.user).first()
        if not profile:
            return Response([])
        posts = Post.objects.filter(profile=profile).order_by("-created_at")
        return Response(PostSerializer(posts, many=True, context={"request": request}).data)

    def post(self, request):
        profile = Profile.objects.filter(user=request.user).first()
        if not profile:
            return _error("Create your profile first")
        serializer = PostSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = serializer.save(profile=profile)
        return Response(PostSerializer(post, context={"request": request}).data, status=status.HTTP_201_CREATED)


class MyPostDetailView(APIView):
    """Редактирование / удаление конкретного поста."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, post_id):
        post = get_object_or_404(Post, id=post_id, profile__user=request.user)
        serializer = PostSerializer(post, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(PostSerializer(post, context={"request": request}).data)

    def delete(self, request, post_id):
        post = get_object_or_404(Post, id=post_id, profile__user=request.user)
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Public Profile ────────────────────────────────────────────────────────────

class UserProfileView(APIView):
    """Публичный профиль пользователя по username."""
    permission_classes = [IsAuthenticated]

    def get(self, request, username):
        profile = get_object_or_404(Profile.objects.select_related("user"), username=username)
        return Response(PublicProfileSerializer(profile, context={"request": request}).data)


# ── Chats ─────────────────────────────────────────────────────────────────────

class ChatsView(APIView):
    """Список личных чатов (как в Telegram) и создание нового чата."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        last_msg_time = Message.objects.filter(chat=OuterRef("pk")).order_by("-created_at").values("created_at")[:1]
        chats = (
            Chat.objects
            .filter(chat_participants__user=request.user)
            .distinct()
            .annotate(last_msg_at=Subquery(last_msg_time))
            .order_by("-last_msg_at", "-created_at")
            .prefetch_related("chat_participants__user", "messages")
        )
        return Response(ChatListSerializer(chats, many=True, context={"request": request}).data)

    def post(self, request):
        serializer = DirectChatCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        peer_id = serializer.validated_data["peer_user_id"]

        if peer_id == request.user.id:
            return _error("Cannot create chat with yourself")

        peer = User.objects.filter(id=peer_id).first()
        if not peer:
            return _error("Peer user not found", status.HTTP_404_NOT_FOUND)

        existing_chat = (
            Chat.objects.annotate(total_participants=Count("participants", distinct=True))
            .filter(total_participants=2, participants=request.user)
            .filter(participants=peer)
            .first()
        )
        if existing_chat:
            return Response(ChatListSerializer(existing_chat, context={"request": request}).data)

        chat = Chat.objects.create()
        ChatParticipant.objects.create(chat=chat, user=request.user)
        ChatParticipant.objects.create(chat=chat, user=peer)
        return Response(ChatListSerializer(chat, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ChatDetailView(APIView):
    """Детальная информация по личному чату."""
    permission_classes = [IsAuthenticated]

    def get(self, request, chat_id):
        chat = get_object_or_404(Chat.objects.prefetch_related("chat_participants__user", "messages"), id=chat_id)
        if not is_chat_participant(request.user, chat):
            return _error("You are not a participant of this chat", status.HTTP_403_FORBIDDEN)
        return Response(ChatListSerializer(chat, context={"request": request}).data)


class ChatMessagesView(APIView):
    """Список и отправка сообщений в личный чат."""
    permission_classes = [IsAuthenticated]

    def get(self, request, chat_id):
        chat = get_object_or_404(Chat, id=chat_id)
        if not is_chat_participant(request.user, chat):
            return _error("You are not a participant of this chat", status.HTTP_403_FORBIDDEN)
        messages = Message.objects.filter(chat=chat).select_related("sender").order_by("created_at")
        return Response(MessageDetailSerializer(messages, many=True, context={"request": request}).data)

    def post(self, request, chat_id):
        chat = get_object_or_404(Chat, id=chat_id)
        if not is_chat_participant(request.user, chat):
            return _error("You are not a participant of this chat", status.HTTP_403_FORBIDDEN)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = Message.objects.create(
            sender=request.user,
            chat=chat,
            type=serializer.validated_data.get("type", "text"),
            text=serializer.validated_data.get("text", ""),
            file=serializer.validated_data.get("file"),
        )
        return Response(MessageDetailSerializer(message, context={"request": request}).data, status=status.HTTP_201_CREATED)


# ── Groups ────────────────────────────────────────────────────────────────────

class GroupsView(APIView):
    """Список групп пользователя и создание новой группы."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(GroupSerializer(_my_groups_qs(request.user), many=True, context={"request": request}).data)

    def post(self, request):
        serializer = GroupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        group = serializer.save(owner=request.user)
        _ensure_group_link(group)
        Enrollment.objects.get_or_create(
            user=request.user, group=group,
            defaults={"role": "owner", "status": "active"},
        )
        return Response(GroupSerializer(group, context={"request": request}).data, status=status.HTTP_201_CREATED)


class GroupDetailView(APIView):
    """Просмотр, редактирование и удаление группы."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id):
        group = _group_or_404(group_id)
        if not _can_access_group(request.user, group):
            return _error("No access to this group", status.HTTP_403_FORBIDDEN)
        return Response(GroupDetailSerializer(group, context={"request": request}).data)

    def patch(self, request, group_id):
        group = _group_or_404(group_id)
        if group.owner_id != request.user.id:
            return _error("Only group owner can modify group", status.HTTP_403_FORBIDDEN)
        serializer = GroupSerializer(group, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        _ensure_group_link(group)
        return Response(GroupDetailSerializer(group, context={"request": request}).data)

    def delete(self, request, group_id):
        group = _group_or_404(group_id)
        if group.owner_id != request.user.id:
            return _error("Only group owner can modify group", status.HTTP_403_FORBIDDEN)
        group.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GroupJoinView(APIView):
    """Вступление в группу или создание заявки для приватной группы."""
    permission_classes = [IsAuthenticated]

    def post(self, request, group_id):
        group = _group_or_404(group_id)
        existing = Enrollment.objects.filter(user=request.user, group=group).first()
        if existing and existing.status == "banned":
            return _error("You are banned in this group", status.HTTP_403_FORBIDDEN)

        if is_group_admin(request.user, group):
            membership, _ = Enrollment.objects.get_or_create(
                user=request.user, group=group,
                defaults={"role": "owner" if group.owner_id == request.user.id else "admin", "status": "active"},
            )
            if membership.status != "active":
                membership.status = "active"
                membership.save(update_fields=["status"])
            return Response(EnrollmentSerializer(membership).data)

        if not group.is_private:
            membership, _ = Enrollment.objects.get_or_create(
                user=request.user, group=group,
                defaults={"role": "member", "status": "active"},
            )
            if membership.status != "active":
                membership.status = "active"
                membership.save(update_fields=["status"])
            return Response(EnrollmentSerializer(membership).data)

        if existing and existing.status == "active":
            return Response(EnrollmentSerializer(existing).data)

        pending = GroupJoinRequest.objects.filter(group=group, user=request.user, status="pending").first()
        if pending:
            return Response(GroupJoinRequestSerializer(pending).data, status=status.HTTP_202_ACCEPTED)

        join_request = GroupJoinRequest.objects.create(group=group, user=request.user, status="pending")
        return Response(
            {"detail": "Join request sent to group admins", "request": GroupJoinRequestSerializer(join_request).data},
            status=status.HTTP_202_ACCEPTED,
        )


class GroupLeaveView(APIView):
    """Выход из группы."""
    permission_classes = [IsAuthenticated]

    def post(self, request, group_id):
        group = _group_or_404(group_id)
        if group.owner_id == request.user.id:
            return _error("Owner cannot leave group. Transfer ownership first.")
        membership = Enrollment.objects.filter(group=group, user=request.user).first()
        if not membership:
            return _error("You are not a member of this group", status.HTTP_404_NOT_FOUND)
        membership.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Group Members ─────────────────────────────────────────────────────────────

class GroupMembersView(APIView):
    """Просмотр участников группы и добавление новых."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id):
        group = _group_or_404(group_id)
        if not is_group_member(request.user, group):
            return _error("Only group members can view members", status.HTTP_403_FORBIDDEN)
        members = Enrollment.objects.filter(group=group).select_related("user").order_by("created_at")
        return Response(GroupMemberDetailSerializer(members, many=True, context={"request": request}).data)

    def post(self, request, group_id):
        group = _group_or_404(group_id)
        if not is_group_admin(request.user, group):
            return _error("Only group admins can add members", status.HTTP_403_FORBIDDEN)
        serializer = GroupMemberAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(id=serializer.validated_data["user_id"]).first()
        if not user:
            return _error("User not found", status.HTTP_404_NOT_FOUND)
        membership, created = Enrollment.objects.get_or_create(
            group=group, user=user,
            defaults={"role": serializer.validated_data.get("role", "member"), "status": "active"},
        )
        if not created:
            membership.role = serializer.validated_data.get("role", membership.role)
            membership.status = "active"
            membership.save(update_fields=["role", "status"])
        return Response(GroupMemberDetailSerializer(membership, context={"request": request}).data, status=status.HTTP_201_CREATED)


class GroupMemberDetailView(APIView):
    """Изменение роли/статуса участника или удаление его из группы."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, group_id, membership_id):
        group = _group_or_404(group_id)
        if not is_group_admin(request.user, group):
            return _error("Only group admins can update members", status.HTTP_403_FORBIDDEN)
        membership = get_object_or_404(Enrollment, id=membership_id, group=group)
        serializer = GroupMemberUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(membership, field, value)
        membership.save(update_fields=list(serializer.validated_data.keys()))
        return Response(EnrollmentSerializer(membership).data)

    def delete(self, request, group_id, membership_id):
        group = _group_or_404(group_id)
        membership = get_object_or_404(Enrollment, id=membership_id, group=group)
        if not is_group_admin(request.user, group) and membership.user_id != request.user.id:
            return _error("Only admin or self can remove membership", status.HTTP_403_FORBIDDEN)
        if membership.role == "owner":
            return _error("Owner membership cannot be deleted")
        membership.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Group Join Requests ───────────────────────────────────────────────────────

class GroupJoinRequestsView(APIView):
    """Список входящих заявок в приватную группу (для админов)."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id):
        group = _group_or_404(group_id)
        if not is_group_admin(request.user, group):
            return _error("Only group admins can view join requests", status.HTTP_403_FORBIDDEN)
        status_filter = request.query_params.get("status")
        qs = GroupJoinRequest.objects.filter(group=group).select_related("user", "reviewed_by").order_by("-created_at")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return Response(GroupJoinRequestSerializer(qs, many=True).data)


class GroupJoinRequestReviewView(APIView):
    """Решение админа по заявке: approve или reject."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, group_id, join_request_id):
        group = _group_or_404(group_id)
        if not is_group_admin(request.user, group):
            return _error("Only group admins can review join requests", status.HTTP_403_FORBIDDEN)
        join_request = get_object_or_404(GroupJoinRequest, id=join_request_id, group=group)
        if join_request.status != "pending":
            return _error("Only pending requests can be reviewed")
        serializer = GroupJoinRequestReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        review_comment = serializer.validated_data.get("review_comment", "")

        if action == "approve":
            membership, _ = Enrollment.objects.get_or_create(
                group=group, user=join_request.user,
                defaults={"role": "member", "status": "active"},
            )
            if membership.status == "banned":
                return _error("This user is banned in group. Unban first.")
            if membership.status != "active":
                membership.status = "active"
                membership.role = "member"
                membership.save(update_fields=["status", "role"])
            join_request.status = "approved"
        else:
            join_request.status = "rejected"

        join_request.review_comment = review_comment
        join_request.reviewed_by = request.user
        join_request.reviewed_at = timezone.now()
        join_request.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at"])
        return Response(GroupJoinRequestSerializer(join_request).data)


class GroupJoinRequestCancelView(APIView):
    """Отмена своей исходящей заявки в приватную группу."""
    permission_classes = [IsAuthenticated]

    def post(self, request, group_id, join_request_id):
        group = _group_or_404(group_id)
        join_request = get_object_or_404(GroupJoinRequest, id=join_request_id, group=group)
        if join_request.user_id != request.user.id:
            return _error("You can cancel only your own join request", status.HTTP_403_FORBIDDEN)
        if join_request.status != "pending":
            return _error("Only pending request can be cancelled")
        join_request.status = "cancelled"
        join_request.reviewed_at = timezone.now()
        join_request.save(update_fields=["status", "reviewed_at"])
        return Response(GroupJoinRequestSerializer(join_request).data)


# ── Group Topics & Messages ───────────────────────────────────────────────────

class GroupTopicsView(APIView):
    """Список тем группы и создание новой темы."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id):
        group = _group_or_404(group_id)
        if not _can_access_group(request.user, group):
            return _error("No access to this group", status.HTTP_403_FORBIDDEN)
        topics = Topic.objects.filter(group=group).order_by("id")
        return Response(TopicSerializer(topics, many=True).data)

    def post(self, request, group_id):
        group = _group_or_404(group_id)
        if not _can_access_group(request.user, group):
            return _error("No access to this group", status.HTTP_403_FORBIDDEN)
        if not is_group_admin(request.user, group):
            return _error("Only group admins can create topics", status.HTTP_403_FORBIDDEN)
        serializer = TopicCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        topic = Topic.objects.create(group=group, title=serializer.validated_data["title"])
        return Response(TopicSerializer(topic).data, status=status.HTTP_201_CREATED)


class TopicMessagesView(APIView):
    """Список и отправка сообщений внутри темы группы."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id, topic_id):
        topic = _topic_or_404(group_id, topic_id)
        if not topic:
            return _error("Topic does not belong to this group", status.HTTP_400_BAD_REQUEST)
        if not is_group_member(request.user, topic.group):
            return _error("Only group members can access topic messages", status.HTTP_403_FORBIDDEN)
        messages = Message.objects.filter(topic=topic).select_related("sender").order_by("created_at")
        return Response(MessageDetailSerializer(messages, many=True, context={"request": request}).data)

    def post(self, request, group_id, topic_id):
        topic = _topic_or_404(group_id, topic_id)
        if not topic:
            return _error("Topic does not belong to this group", status.HTTP_400_BAD_REQUEST)
        if not is_group_member(request.user, topic.group):
            return _error("Only group members can access topic messages", status.HTTP_403_FORBIDDEN)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = Message.objects.create(
            sender=request.user,
            group=topic.group,
            topic=topic,
            type=serializer.validated_data.get("type", "text"),
            text=serializer.validated_data.get("text", ""),
            file=serializer.validated_data.get("file"),
        )
        return Response(MessageDetailSerializer(message, context={"request": request}).data, status=status.HTTP_201_CREATED)


class GroupMessagesView(APIView):
    """Список и отправка сообщений в группу (без темы)."""
    permission_classes = [IsAuthenticated]

    def get(self, request, group_id):
        group = _group_or_404(group_id)
        if not is_group_member(request.user, group):
            return _error("Only group members can access group messages", status.HTTP_403_FORBIDDEN)
        messages = (
            Message.objects.filter(group=group, topic__isnull=True)
            .select_related("sender")
            .order_by("created_at")
        )
        return Response(MessageDetailSerializer(messages, many=True, context={"request": request}).data)

    def post(self, request, group_id):
        group = _group_or_404(group_id)
        if not is_group_member(request.user, group):
            return _error("Only group members can access group messages", status.HTTP_403_FORBIDDEN)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = Message.objects.create(
            sender=request.user,
            group=group,
            type=serializer.validated_data.get("type", "text"),
            text=serializer.validated_data.get("text", ""),
            file=serializer.validated_data.get("file"),
        )
        return Response(MessageDetailSerializer(message, context={"request": request}).data, status=status.HTTP_201_CREATED)


# ── Channels ──────────────────────────────────────────────────────────────────

class ChannelsView(APIView):
    """Список каналов пользователя и создание нового канала."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ChannelSerializer(_my_channels_qs(request.user), many=True, context={"request": request}).data)

    def post(self, request):
        serializer = ChannelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        channel = serializer.save(owner=request.user)
        Follow.objects.get_or_create(user=request.user, channel=channel, defaults={"role": "owner"})
        return Response(ChannelSerializer(channel, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ChannelDetailView(APIView):
    """Просмотр канала, редактирование и удаление."""
    permission_classes = [IsAuthenticated]

    def get(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if not _can_access_channel(request.user, channel):
            return _error("No access to this channel", status.HTTP_403_FORBIDDEN)
        return Response(ChannelDetailSerializer(channel, context={"request": request}).data)

    def patch(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if channel.owner_id != request.user.id:
            return _error("Only channel owner can modify channel", status.HTTP_403_FORBIDDEN)
        serializer = ChannelSerializer(channel, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(ChannelDetailSerializer(channel, context={"request": request}).data)

    def delete(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if channel.owner_id != request.user.id:
            return _error("Only channel owner can modify channel", status.HTTP_403_FORBIDDEN)
        channel.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChannelFollowView(APIView):
    """Подписка на канал."""
    permission_classes = [IsAuthenticated]

    def post(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if channel.is_private and not is_channel_admin(request.user, channel):
            return _error("Cannot follow private channel directly", status.HTTP_403_FORBIDDEN)
        follow, _ = Follow.objects.get_or_create(user=request.user, channel=channel, defaults={"role": "subscriber"})
        return Response(FollowSerializer(follow).data)


class ChannelUnfollowView(APIView):
    """Отписка от канала."""
    permission_classes = [IsAuthenticated]

    def post(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        follow = Follow.objects.filter(user=request.user, channel=channel).first()
        if not follow:
            return _error("You are not following this channel", status.HTTP_404_NOT_FOUND)
        if follow.role == "owner":
            return _error("Channel owner cannot unfollow")
        follow.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChannelFollowersView(APIView):
    """Список подписчиков канала (для админов)."""
    permission_classes = [IsAuthenticated]

    def get(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if not is_channel_admin(request.user, channel):
            return _error("Only channel admins can view followers", status.HTTP_403_FORBIDDEN)
        followers = Follow.objects.filter(channel=channel).select_related("user").order_by("created_at")
        return Response(ChannelFollowerDetailSerializer(followers, many=True, context={"request": request}).data)


class ChannelPostsView(APIView):
    """Список постов канала и публикация нового поста."""
    permission_classes = [IsAuthenticated]

    def get(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if not _can_access_channel(request.user, channel):
            return _error("No access to this channel", status.HTTP_403_FORBIDDEN)
        posts = ChannelPost.objects.filter(channel=channel).order_by("-created_at")
        return Response(ChannelPostSerializer(posts, many=True, context={"request": request}).data)

    def post(self, request, channel_id):
        channel = _channel_or_404(channel_id)
        if not _can_access_channel(request.user, channel):
            return _error("No access to this channel", status.HTTP_403_FORBIDDEN)
        if not is_channel_admin(request.user, channel):
            return _error("Only channel admins can publish posts", status.HTTP_403_FORBIDDEN)
        serializer = ChannelPostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = ChannelPost.objects.create(
            channel=channel,
            description=serializer.validated_data.get("description", ""),
            file=serializer.validated_data.get("file"),
        )
        return Response(ChannelPostSerializer(post, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ChannelPostCommentsView(APIView):
    """Список комментариев к посту и добавление комментария."""
    permission_classes = [IsAuthenticated]

    def get(self, request, channel_id, post_id):
        post = _channel_post_or_404(channel_id, post_id)
        if not post:
            return _error("Post does not belong to this channel", status.HTTP_400_BAD_REQUEST)
        if not _can_access_channel(request.user, post.channel):
            return _error("No access to this post", status.HTTP_403_FORBIDDEN)
        comments = Comment.objects.filter(post=post).order_by("created_at")
        return Response(CommentSerializer(comments, many=True, context={"request": request}).data)

    def post(self, request, channel_id, post_id):
        post = _channel_post_or_404(channel_id, post_id)
        if not post:
            return _error("Post does not belong to this channel", status.HTTP_400_BAD_REQUEST)
        if not _can_access_channel(request.user, post.channel):
            return _error("No access to this post", status.HTTP_403_FORBIDDEN)
        serializer = CommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = Comment.objects.create(post=post, user=request.user, comment=serializer.validated_data["comment"])
        return Response(CommentSerializer(comment, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ChannelPostLikesView(APIView):
    """Лайки поста: список, поставить, убрать."""
    permission_classes = [IsAuthenticated]

    def get(self, request, channel_id, post_id):
        post = _channel_post_or_404(channel_id, post_id)
        if not post:
            return _error("Post does not belong to this channel", status.HTTP_400_BAD_REQUEST)
        if not _can_access_channel(request.user, post.channel):
            return _error("No access to this post", status.HTTP_403_FORBIDDEN)
        likes = Like.objects.filter(post=post).order_by("created_at")
        return Response(LikeSerializer(likes, many=True, context={"request": request}).data)

    def post(self, request, channel_id, post_id):
        post = _channel_post_or_404(channel_id, post_id)
        if not post:
            return _error("Post does not belong to this channel", status.HTTP_400_BAD_REQUEST)
        if not _can_access_channel(request.user, post.channel):
            return _error("No access to this post", status.HTTP_403_FORBIDDEN)
        like, _ = Like.objects.get_or_create(post=post, user=request.user)
        return Response(LikeSerializer(like, context={"request": request}).data, status=status.HTTP_201_CREATED)

    def delete(self, request, channel_id, post_id):
        post = _channel_post_or_404(channel_id, post_id)
        if not post:
            return _error("Post does not belong to this channel", status.HTTP_400_BAD_REQUEST)
        if not _can_access_channel(request.user, post.channel):
            return _error("No access to this post", status.HTTP_403_FORBIDDEN)
        deleted, _ = Like.objects.filter(post=post, user=request.user).delete()
        if not deleted:
            return _error("Like not found", status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Message Reactions ─────────────────────────────────────────────────────────

class MessageReactionsView(APIView):
    """Реакции на сообщение: список и добавление."""
    permission_classes = [IsAuthenticated]

    def get(self, request, message_id):
        message = get_object_or_404(Message.objects.select_related("chat", "group", "topic__group"), id=message_id)
        if not _can_access_message(request.user, message):
            return _error("No access to this message", status.HTTP_403_FORBIDDEN)
        reactions = Reaction.objects.filter(message=message).order_by("id")
        return Response(ReactionSerializer(reactions, many=True, context={"request": request}).data)

    def post(self, request, message_id):
        message = get_object_or_404(Message.objects.select_related("chat", "group", "topic__group"), id=message_id)
        if not _can_access_message(request.user, message):
            return _error("No access to this message", status.HTTP_403_FORBIDDEN)
        serializer = ReactionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reaction, _ = Reaction.objects.get_or_create(
            user=request.user, message=message, react=serializer.validated_data["react"],
        )
        return Response(ReactionSerializer(reaction, context={"request": request}).data, status=status.HTTP_201_CREATED)


class MessageReactionDeleteView(APIView):
    """Удаление своей реакции."""
    permission_classes = [IsAuthenticated]

    def delete(self, request, message_id, reaction_id):
        message = get_object_or_404(Message, id=message_id)
        if not _can_access_message(request.user, message):
            return _error("No access to this message", status.HTTP_403_FORBIDDEN)
        reaction = get_object_or_404(Reaction, id=reaction_id, message=message)
        if reaction.user_id != request.user.id:
            return _error("You can remove only your own reaction", status.HTTP_403_FORBIDDEN)
        reaction.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Dialogs (Главная как в Telegram) ─────────────────────────────────────────

class DialogsView(APIView):
    """
    Главная страница как в Telegram.
    Все чаты, группы и каналы в одном списке, отсортированные по последней активности.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        dialogs = []

        # 1. Личные чаты
        chats = (
            Chat.objects.filter(chat_participants__user=user)
            .distinct()
            .prefetch_related("chat_participants__user", "messages")
        )
        for chat in chats:
            other = chat.chat_participants.exclude(user=user).select_related("user").first()
            if other:
                try:
                    p = other.user.profile
                    title = f"{p.first_name} {p.last_name}".strip() or p.username
                    avatar_url = _build_avatar_url(request, p.avatar)
                except Exception:
                    title = str(other.user.phone_number)
                    avatar_url = None
            else:
                title = "Chat"
                avatar_url = None

            last_msg = chat.messages.order_by("-created_at").first()
            dialogs.append({
                "type": "chat",
                "id": chat.id,
                "title": title,
                "avatar": avatar_url,
                "last_message": self._format_message(last_msg),
                "last_activity": last_msg.created_at if last_msg else chat.created_at,
            })

        # 2. Группы
        for group in _my_groups_qs(user).prefetch_related("messages"):
            last_msg = group.messages.order_by("-created_at").first()
            dialogs.append({
                "type": "group",
                "id": group.id,
                "title": group.name,
                "avatar": _build_avatar_url(request, group.avatar),
                "last_message": self._format_message(last_msg),
                "last_activity": last_msg.created_at if last_msg else group.created_at,
            })

        # 3. Каналы
        for channel in _my_channels_qs(user).prefetch_related("posts"):
            last_post = channel.posts.order_by("-created_at").first()
            dialogs.append({
                "type": "channel",
                "id": channel.id,
                "title": channel.title,
                "avatar": _build_avatar_url(request, channel.avatar),
                "last_message": {
                    "text": last_post.description if last_post and last_post.description else "📎 Медиа",
                    "type": "file" if last_post and last_post.file and not last_post.description else "text",
                    "created_at": last_post.created_at,
                } if last_post else None,
                "last_activity": last_post.created_at if last_post else channel.created_at,
            })

        dialogs.sort(key=lambda d: d["last_activity"] or "", reverse=True)
        return Response(dialogs)

    @staticmethod
    def _format_message(msg):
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

