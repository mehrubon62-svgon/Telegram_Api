from django.urls import path

from .views import *

urlpatterns = [
    # ── Главная (как в Telegram) ──────────────────────────────────────────────
    path("dialogs/", DialogsView.as_view(), name="dialogs"),

    # ── Me ────────────────────────────────────────────────────────────────────
    path("me/", MeOverviewView.as_view(), name="me-overview"),
    path("me/profile/", MeProfileView.as_view(), name="me-profile"),
    path("me/groups/", MeGroupsView.as_view(), name="me-groups"),
    path("me/channels/", MeChannelsView.as_view(), name="me-channels"),
    path("me/chats/", MeChatsView.as_view(), name="me-chats"),
    path("me/group-memberships/", MeGroupMembershipsView.as_view(), name="me-group-memberships"),
    path("me/group-join-requests/", MeGroupJoinRequestsView.as_view(), name="me-group-join-requests"),
    path("me/channel-subscriptions/", MeChannelSubscriptionsView.as_view(), name="me-channel-subscriptions"),
    path("me/posts/", MyPostsView.as_view(), name="my-posts"),
    path("me/posts/<int:post_id>/", MyPostDetailView.as_view(), name="my-post-detail"),

    # ── Profiles ──────────────────────────────────────────────────────────────
    path("profiles/<str:username>/", UserProfileView.as_view(), name="user-profile"),

    # ── Chats ─────────────────────────────────────────────────────────────────
    path("chats/", ChatsView.as_view(), name="chats"),
    path("chats/<int:chat_id>/", ChatDetailView.as_view(), name="chat-detail"),
    path("chats/<int:chat_id>/messages/", ChatMessagesView.as_view(), name="chat-messages"),

    # ── Groups ────────────────────────────────────────────────────────────────
    path("groups/", GroupsView.as_view(), name="groups"),
    path("groups/<int:group_id>/", GroupDetailView.as_view(), name="group-detail"),
    path("groups/<int:group_id>/join/", GroupJoinView.as_view(), name="group-join"),
    path("groups/<int:group_id>/join-requests/", GroupJoinRequestsView.as_view(), name="group-join-requests"),
    path(
        "groups/<int:group_id>/join-requests/<int:join_request_id>/review/",
        GroupJoinRequestReviewView.as_view(),
        name="group-join-request-review",
    ),
    path(
        "groups/<int:group_id>/join-requests/<int:join_request_id>/cancel/",
        GroupJoinRequestCancelView.as_view(),
        name="group-join-request-cancel",
    ),
    path("groups/<int:group_id>/leave/", GroupLeaveView.as_view(), name="group-leave"),
    path("groups/<int:group_id>/members/", GroupMembersView.as_view(), name="group-members"),
    path("groups/<int:group_id>/members/<int:membership_id>/", GroupMemberDetailView.as_view(), name="group-member-detail"),
    path("groups/<int:group_id>/messages/", GroupMessagesView.as_view(), name="group-messages"),
    path("groups/<int:group_id>/topics/", GroupTopicsView.as_view(), name="group-topics"),
    path("groups/<int:group_id>/topics/<int:topic_id>/messages/", TopicMessagesView.as_view(), name="topic-messages"),

    # ── Channels ──────────────────────────────────────────────────────────────
    path("channels/", ChannelsView.as_view(), name="channels"),
    path("channels/<int:channel_id>/", ChannelDetailView.as_view(), name="channel-detail"),
    path("channels/<int:channel_id>/follow/", ChannelFollowView.as_view(), name="channel-follow"),
    path("channels/<int:channel_id>/unfollow/", ChannelUnfollowView.as_view(), name="channel-unfollow"),
    path("channels/<int:channel_id>/followers/", ChannelFollowersView.as_view(), name="channel-followers"),
    path("channels/<int:channel_id>/posts/", ChannelPostsView.as_view(), name="channel-posts"),
    path("channels/<int:channel_id>/posts/<int:post_id>/comments/", ChannelPostCommentsView.as_view(), name="channel-post-comments"),
    path("channels/<int:channel_id>/posts/<int:post_id>/likes/", ChannelPostLikesView.as_view(), name="channel-post-likes"),

    # ── Messages ──────────────────────────────────────────────────────────────
    path("messages/<int:message_id>/reactions/", MessageReactionsView.as_view(), name="message-reactions"),
    path("messages/<int:message_id>/reactions/<int:reaction_id>/", MessageReactionDeleteView.as_view(), name="message-reaction-delete"),
]
