"""The fake server (_b/stub) answers with the names and types the game reads.

    python -B tests/stub_test.py            the server runs from a temporary copy on a free port, without TLS

The game does not check an answer: a name it does not know is dropped and the one it wants stays null, which then crashes
it far away (1.3.0: the consent page, the lobby, the hunter info). SHAPES is what app.Net_APIServer.*Response of the beta
holds; _monster_port/rc-1.3.1/research/crash1229/shapes.py prints it from an il2cpp dump. No dump is needed here.
"""
import base64
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import msgpack

KIT = Path(__file__).resolve().parents[1]
INGEST = "api.ingest.capcomjp-router.com"
API, HJM, MTM = "api.obt.wilds.monsterhunter.com", "hjm.rebe.capcom.com", "mtm.rebe.capcom.com"

SHAPES = {
    "/auth/login": {"IpAddress": "String", "IpAddressHash": "String", "SessionId": "String", "SubHash": "String", "UserId": "String", "IsInCommunityBan": "Boolean"},
    "/auth/register": {"SessionId": "String", "UserId": "String"},
    "/auth/ticket": {"Ticket": "String"},
    "/ban/info": {"UnlockTime": "Int64", "BanReasons": ["Enum:EnumReportBanReason"], "Status": "Enum:EnumUserBanType"},
    "/block/block": {"OperationId": "UInt32"},
    "/block/list": {"BlockedHunter": [{"BlockedAt": "Int64", "HunterId": "String", "HunterName": "String", "ShortId": "String", "UniqueId": "String", "UserId": "String", "HunterRank": "Int32", "MasterRank": "Int32", "Platform": "Enum:EnumAuthPlatformType"}], "OperationId": "UInt32", "IsConsistent": "Boolean"},
    "/block/unblock": {"OperationId": "UInt32"},
    "/chat/circle/log": {"CircleChatLogs": [{}]},
    "/chat/circle/send": {},
    "/chat/private/send": {},
    "/chat/system/send": {},
    "/circle/active/set": {},
    "/circle/active/unset": {},
    "/circle/change_leader": {"MemberList": [{}]},
    "/circle/create": {"CircleInfo": {}},
    "/circle/delete": {},
    "/circle/edit": {},
    "/circle/edit_leader_card": {},
    "/circle/house/bgm_track_get": {"BgmTrackId": "Int32"},
    "/circle/house/bgm_track_update": {},
    "/circle/house/change_editor": {},
    "/circle/house/check_editor": {"IsEditor": "Boolean"},
    "/circle/house/download": {"DownloadUrl": "String"},
    "/circle/house/poogie_get": {"Poogie": {}},
    "/circle/house/poogie_update": {},
    "/circle/house/room_service_download": {"DownloadUrl": "String"},
    "/circle/house/room_service_upload": {"SignedHeaders": [{}], "UploadUrl": "String"},
    "/circle/house/upload": {"SignedHeaders": [{}], "UploadUrl": "String"},
    "/circle/info": {"CircleInfo": {}},
    "/circle/info_by_short_id": {"CircleInfo": {}},
    "/circle/invite": {"SendInvite": {}},
    "/circle/invite/received/accept": {},
    "/circle/invite/received/list": {"ReceivedInvites": [{}]},
    "/circle/invite/received/reject": {},
    "/circle/invite/send/cancel": {},
    "/circle/invite/send/list": {"SendInvites": [{}]},
    "/circle/join_request": {"SendJoinRequest": {}},
    "/circle/join_request/received/accept": {},
    "/circle/join_request/received/list": {"ReceivedJoinRequests": [{}]},
    "/circle/join_request/received/list_all": {"ReceivedJoinRequests": [{}]},
    "/circle/join_request/received/reject": {},
    "/circle/join_request/send/cancel": {},
    "/circle/join_request/send/list": {"SendJoinRequests": [{}]},
    "/circle/leader_info_get": {"HunterInfo": {}, "HideComments": "Boolean"},
    "/circle/leader_info_get_by_circle_ids": {"HunterInfos": [{}]},
    "/circle/leader_transfer_target_change": {},
    "/circle/list_joined": {"JoinedCircleInfo": [{"JoinedAt": "Int64", "CircleInfo": {"CircleId": "String", "CircleShortId": "String", "Comment": "String", "GenreStatsIcons": ["Int32"], "Icon": "UInt64", "LeaderComment": "String", "LeaderCommentUpdatedAt": "Int64", "LeaderHunterId": "String", "Name": "String", "PendingLeaderHunterId": "String", "StatsLastAchievedAt": "Int64", "SubLeaderHunterIds": ["String"], "LeaderHunterInfo": {"ActiveCircleId": "String", "Hr": "Int64", "HunterId": "String", "HunterName": "String", "Mr": "Int64", "OtomoName": "String", "ShortId": "String", "UserInfo": {"UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "FriendRequestRestriction": "Boolean", "CrossplayEnabled": "Boolean", "FollowRestriction": "Boolean"}, "CrownBadgeType": "Int32", "IsSocialRestriction": "Boolean"}, "PickupStats": {"BronzeAchievedAt": "Int64", "GoldAchievedAt": "Int64", "SilverAchievedAt": "Int64", "Score": "Int32", "Difficulty": "Enum:EnumCircleStatsDifficulty", "StatsId": "Int32"}, "Language": "Enum:EnumPlayerLanguage", "LeaderTransferTarget": "Enum:EnumCircleLeaderTransferTarget", "MemberCount": "UInt32", "HouseEditorAuth": "Enum:EnumCircleHouseEditorAuth", "PlatformType": "Enum:EnumAuthPlatformType", "Policy": "Enum:EnumCirclePolicy", "Requirements": "Enum:EnumCircleRequirements", "JoinApprovalType": "Enum:EnumCircleJoinApprovalType", "HideComments": "Boolean", "IsLeaderSocialRestriction": "Boolean", "IsUnlockedCircleHouse": "Boolean", "IsUsingDefaultCircleName": "Boolean", "IsCrossPlatform": "Boolean"}, "Role": "Enum:EnumCircleRole", "IsActiveCircle": "Boolean"}]},
    "/circle/member/change_role": {},
    "/circle/member/kick": {},
    "/circle/member/leave": {},
    "/circle/member/list": {"MemberList": [{}]},
    "/circle/new_leader_accept": {"CircleInfo": {}},
    "/circle/new_leader_confirm": {},
    "/circle/new_leader_reject": {},
    "/circle/rename": {},
    "/circle/search": {"SearchResults": [{}], "IsPartial": "Boolean"},
    "/circle/stats/list": {"CircleStatsList": [{}], "GenreStatsList": [{}]},
    "/circle/stats/pickup": {},
    "/circle/stats/register": {},
    "/community/env_link_invitation/send": {},
    "/community/env_link_invitation/update": {},
    "/community/invitation/received_list": {"List": [{"InvitationSendAt": "Int64", "HunterInfo": {"ActiveCircleId": "String", "Hr": "Int64", "HunterId": "String", "HunterName": "String", "Mr": "Int64", "OtomoName": "String", "ShortId": "String", "UserInfo": {"UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "FriendRequestRestriction": "Boolean", "CrossplayEnabled": "Boolean", "FollowRestriction": "Boolean"}, "CrownBadgeType": "Int32", "IsSocialRestriction": "Boolean"}, "OptionInfo": {"LinkPartyInfo": {"LinkPartyId": "String"}, "EnvLinkInviteInfo": {"LinkPartyId": "String", "QuestSessionId": "String", "FieldLevel": "Int32", "HostProgress": "Int16", "StageId": {"m_value": "Int32"}}, "CircleInfo": {"CircleId": "String", "CircleName": "String"}}, "InvitationType": "Enum:EnumCommunityInvitationType"}]},
    "/community/invitation/send": {},
    "/community/invitation/send_list": {"List": [{}]},
    "/crash_report/metadata": {"MetadataId": "String", "IsDumpUploadRequired": "Boolean"},
    "/crash_report/upload_status": {"InquiryId": "String", "IsUploaded": "Boolean"},
    "/crash_report/upload_url": {"SignedHeaders": [{}], "UploadUrl": "String"},
    "/delivery_data/get": {"FreeDlcProducts": [{"CategoryId": "Int64", "Id": "String", "ProductId": "Int64", "ReleaseTime": "Int64"}], "TimedReleaseQuestList": [{"MissionId": "Int64", "ReleaseTime": "Int64"}], "TitleBannerInfo": [{"DownloadUrl": "String", "EndTime": "Int64", "Id": "String", "Label": "Int64", "MessageAssetContentStr": "String", "ProductId": "Int64", "ProductOrigin": "String", "RedirectUri": "String", "StartTime": "Int64", "LinkType": "Enum:EnumDeliveryTitleBannerLinkType", "CompressedSize": "UInt32", "OriginSize": "UInt32", "Priority": "Int32", "TargetUserType": "Enum:EnumDeliveryTitleBannerTargetUserType"}], "ExParamsInfo": {"ContentStr": "String", "EndTime": "Int64", "Id": "String", "StartTime": "Int64"}, "BountyList": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "LimitedEventList": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "Message": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "Quests": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "SeasonEvents": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "DlcProducts": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}, "DlcRecommendMessages": {"BeginOffset": "Int64", "Body": "String", "Codec": "String", "CompressedSize": "Int64", "OriginSize": "Int64"}},
    "/delivery_data/get_free_dlc_list": {"DataList": [{}]},
    "/delivery_data/get_login_bonus": {"BeginnerLoginBonus": [{"Id": "String", "ItemId": "Int64", "ItemType": "Enum:EnumDeliveryItemType", "LoginCount": "UInt32", "Num": "UInt32"}], "ComebackLoginBonus": [{"Id": "String", "ItemId": "Int64", "ItemType": "Enum:EnumDeliveryItemType", "LoginCount": "UInt32", "Num": "UInt32"}], "DailyLoginBonus": [{"Id": "String", "ItemId": "Int64", "ItemType": "Enum:EnumDeliveryItemType", "Num": "UInt32"}], "GetDataAt": "Int64", "SpecialLoginBonus": [{"ContentStr": "String", "EndTime": "Int64", "Id": "String", "StartTime": "Int64"}]},
    "/delivery_data/received_login_bonus": {},
    "/follow": {"OperationId": "String"},
    "/follow/delete": {"OperationId": "String"},
    "/follow/follower/list": {"FollowerHunterNum": "Int64", "FollowerList": [{}], "NextQueryKey": "Int64"},
    "/follow/list": {"FollowHunterNum": "Int64", "FollowList": [{}], "NextQueryKey": "Int64"},
    "/follow/total_list": {"FollowList": [{"HunterId": "String", "RegisteredAt": "Int64", "UniqueId": "String", "UserId": "String", "IsPair": "Boolean"}], "FollowerNum": "Int64", "LastOperationId": "String"},
    "/friend/delete": {"FriendList": [{}]},
    "/friend/list": {"FriendList": [{"RegisteredAt": "Int64", "HunterInfo": {"ActiveCircleIcon": "UInt64", "BaseInfo": {"ActiveCircleId": "String", "Hr": "Int64", "HunterId": "String", "HunterName": "String", "Mr": "Int64", "OtomoName": "String", "ShortId": "String", "UserInfo": {"UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "FriendRequestRestriction": "Boolean", "CrossplayEnabled": "Boolean", "FollowRestriction": "Boolean"}, "CrownBadgeType": "Int32", "IsSocialRestriction": "Boolean"}, "StatusInfo": {"LoginTime": "Int64", "LogoutTime": "Int64", "LinkPartyRecruitStatus": "Enum:EnumLinkPartyRecruitStatus", "LinkPartyStatus": "Enum:EnumLinkPartyStatus", "LoginStatus": "Enum:EnumHunterLoginStatus", "FieldId": "Int32", "MemberListProgressId": "Int32", "ProgressDegree": "Int32", "QuestType": "Int32", "Weapon": "Int32", "IsStartQuest": "Boolean", "IsQuestHost": "Boolean"}}}]},
    "/friend/relationship_list": {"FriendList": [{}]},
    "/friend/request": {},
    "/friend/request/accept": {"AcceptedHunterInfo": {}},
    "/friend/request/cancel": {},
    "/friend/request/reject": {},
    "/hunter/animal_island/log_send": {},
    "/hunter/chara_recipe/delete": {},
    "/hunter/chara_recipe/download": {"DownloadUrl": "String", "CreateHunterInfo": {}, "CharaRecipeType": "Enum:EnumHunterCharaRecipeType"},
    "/hunter/chara_recipe/list": {"CharaRecipes": [{}]},
    "/hunter/chara_recipe/upload": {"DownloadKey": "String", "SignedHeaders": [{}], "UploadUrl": "String"},
    "/hunter/character_creation/get": {"DownloadUrl": "String"},
    "/hunter/character_creation/upload": {"SignedHeaders": [{"HeaderKey": "String", "HeaderValues": ["String"]}], "UploadUrl": "String"},
    "/hunter/delete": {},
    "/hunter/hidden_status/set": {},
    "/hunter/house/download": {"DownloadUrl": "String"},
    "/hunter/house/upload": {"SignedHeaders": [{}], "UploadUrl": "String"},
    "/hunter/info_get": {"HunterInfo": {"ActiveCircleId": "String", "Hr": "Int64", "HunterId": "String", "HunterName": "String", "Mr": "Int64", "OtomoName": "String", "ShortId": "String", "UserInfo": {"UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "FriendRequestRestriction": "Boolean", "CrossplayEnabled": "Boolean", "FollowRestriction": "Boolean"}, "CrownBadgeType": "Int32", "IsSocialRestriction": "Boolean"}},
    "/hunter/list": {"HunterList": [{"BaseInfo": {"ActiveCircleId": "String", "Hr": "Int64", "HunterId": "String", "HunterName": "String", "Mr": "Int64", "OtomoName": "String", "ShortId": "String", "UserInfo": {"UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "FriendRequestRestriction": "Boolean", "CrossplayEnabled": "Boolean", "FollowRestriction": "Boolean"}, "CrownBadgeType": "Int32", "IsSocialRestriction": "Boolean"}, "StatusInfo": {"LoginTime": "Int64", "LogoutTime": "Int64", "LinkPartyRecruitStatus": "Enum:EnumLinkPartyRecruitStatus", "LinkPartyStatus": "Enum:EnumLinkPartyStatus", "LoginStatus": "Enum:EnumHunterLoginStatus", "FieldId": "Int32", "MemberListProgressId": "Int32", "ProgressDegree": "Int32", "QuestType": "Int32", "Weapon": "Int32", "IsStartQuest": "Boolean", "IsQuestHost": "Boolean"}}]},
    "/hunter/list_by_ids": {"HunterList": [{}]},
    "/hunter/profile/get": {"DownloadUrl": "String"},
    "/hunter/profile/update": {"SignedHeaders": [{"HeaderKey": "String", "HeaderValues": ["String"]}], "UploadUrl": "String"},
    "/hunter/search_by_id": {"TargetHunterInfo": {}},
    "/hunter/search_by_short_id": {"TargetHunterInfo": {}},
    "/hunter/sync": {"SaveSlotInfoList": [{"HunterId": "String", "HunterName": "String", "OtomoName": "String", "ShortId": "String", "SaveSlot": "Int32", "IsHiddenStatus": "Boolean"}], "InvalidClientHunterIdList": ["String"], "InvalidSaveSlotInfoList": [{"HunterId": "String", "HunterName": "String", "LastLoginAt": "Int64", "ShortId": "String", "Mr": "Int32", "SaveSlot": "Int32", "Hr": "Int32"}]},
    "/hunter/update/info": {},
    "/hunter/update/name": {},
    "/hunter/update/otomo_name": {},
    "/hunter/update/rank": {},
    "/hunter/update/unlocked_my_house": {},
    "/link_party/env_link_invite/received/accept": {},
    "/link_party/env_link_invite/received/reject": {},
    "/link_party/env_link_invite/send/cancel": {},
    "/link_party/env_link_invite/send/cancel_all": {},
    "/link_party/invite/received/accept": {},
    "/link_party/invite/received/reject": {},
    "/link_party/invite/received/reject_all": {},
    "/link_party/invite/send/cancel": {},
    "/link_party/invite/send/cancel_all": {},
    "/link_party/recruit/delete": {},
    "/link_party/recruit/join": {"SessionId": "String"},
    "/link_party/recruit/update": {},
    "/link_party/recruit_board/create": {"RecruitBoardId": "String"},
    "/link_party/recruit_board/delete": {},
    "/link_party/recruit_board/search": {"SearchResults": [{}]},
    "/link_party/recruit_board/session_join": {"SessionId": "String"},
    "/link_party/recruit_board/session_touch": {},
    "/link_party/recruit_board/session_update": {},
    "/link_party/recruit_board/update": {},
    "/lobby/auto_join": {"ConnectionInfo": [{"Endpoint": "String", "RoomId": "String"}]},
    "/lobby/circle/join": {"LobbyId": "String", "ConnectionInfo": {"Endpoint": "String", "RoomId": "String"}, "WelcomeInfo": {"LobbyStartTime": "Int64", "ShortId": "String", "Language": "Int32", "Level": "Int32", "LobbyType": "Int32", "MaxMemberCount": "Int32", "PlayStyle": "Int32", "IsFreeMatch": "Boolean", "IsFriendOpen": "Boolean"}, "DummyUpdateIntervalSec": "Int32"},
    "/lobby/circle/list": {"CircleLobbies": [{}]},
    "/lobby/dummy/touch": {"ConnectionInfo": {"Endpoint": "String", "RoomId": "String"}},
    "/lobby/friend/jump": {"ConnectionInfo": {"Endpoint": "String", "RoomId": "String"}},
    "/lobby/join": {"ConnectionInfo": {"Endpoint": "String", "RoomId": "String"}},
    "/lobby/private/create": {"LobbyId": "String", "ConnectionInfo": {"Endpoint": "String", "RoomId": "String"}, "WelcomeInfo": {"LobbyStartTime": "Int64", "ShortId": "String", "Language": "Int32", "Level": "Int32", "LobbyType": "Int32", "MaxMemberCount": "Int32", "PlayStyle": "Int32", "IsFreeMatch": "Boolean", "IsFriendOpen": "Boolean"}, "DummyUpdateIntervalSec": "Int32"},
    "/lobby/search": {"SearchResults": [{}]},
    "/obt/play": {},
    "/obt/played_info": {"PlayedAscendanceClearNos": ["Enum:EnumPlayerClearNo"], "PlayedAscendanceObtNos": ["Int32"], "PlayedObtNos": ["Int32"]},
    "/obt/receive_reward": {},
    "/offline/notification_list": {"List": [{"NotifyId": "String", "NotifySendAt": "Int64", "OptionInfo": {"CircleInfo": {"CircleId": "String", "CircleName": "String"}, "HunterInfo": {"HunterId": "String", "HunterName": "String", "ShortId": "String", "UniqueId": "String", "UserId": "String", "PlatformType": "Enum:EnumAuthPlatformType", "IsSocialRestriction": "Boolean"}}, "NotifyType": "Enum:EnumOfflineNotificationOfflineNotification"}]},
    "/present/list": {"Contents": [{"ClosedAt": "Int64", "ContentId": "String", "ContentList": [{"Num": "Int32", "ItemId": "Int32", "ItemType": "Int32"}], "ContentMessage": "String", "MessageId": "Int64", "MessageString": "String", "MessageValue": "Int64", "OpenedAt": "Int64", "ContentType": "Int32", "IsReceived": "Boolean"}], "PresentInfo": {"PresentsCount": "Int32", "ReceivedType": "Int32", "IsUnReceived": "Boolean"}},
    "/present/receive": {"ReceivedIds": ["String"]},
    "/quest/host_hunter/send": {},
    "/quest/log/send": {},
    "/quest/session/end": {},
    "/quest/session/join": {"QuestEndpoint": "String"},
    "/quest/session/start": {"QuestSessionId": "String"},
    "/quest/session/update": {},
    "/quest/signal/auto_join": {"QuestEndpoint": "String", "QuestSessionId": "String"},
    "/quest/signal/create": {},
    "/quest/signal/delete": {},
    "/quest/signal/search": {"SearchResults": [{}]},
    "/quest/signal/touch": {},
    "/ranking/animal/best_record": {"Content": "Nullable"},
    "/ranking/animal/board": {"Contents": [{}], "TotalCount": "Int32"},
    "/ranking/animal/board_circle": {"Contents": [{}]},
    "/ranking/animal/register": {},
    "/ranking/quest_time/best_record": {"Content": "Nullable"},
    "/ranking/quest_time/board": {"Contents": [{}], "TotalCount": "Int32"},
    "/ranking/quest_time/board_circle": {"Contents": [{}]},
    "/ranking/quest_time/board_friend": {"Contents": [{}]},
    "/ranking/quest_time/register": {},
    "/ranking/quest_time/session/join": {},
    "/ranking/quest_time/session/start": {"RankingSessionId": "String"},
    "/ranking/shooting_game/board_circle": {"Contents": [{}]},
    "/ranking/shooting_game/board_friend": {"Contents": [{}]},
    "/ranking/shooting_game/board_hunter_ids": {"Contents": [{}]},
    "/ranking/shooting_game/register": {"FailedContents": [{}]},
    "/report": {},
    "/report/quest/bol": {"Continuous": "Boolean"},
    "/setting/analysis": {},
    "/setting/crossplay": {},
    "/setting/crown_badge": {},
    "/setting/follow_restriction": {},
    "/setting/friend_request_restriction": {},
    "/steam/price": {"Prices": [{}]},
    "/sys/health": {},
    "/sys/speed": {},
}
# Empty in an answer the game lives with: recorded from the real server, or asked by itself and only kept (quest/session, ranking)
MAY_BE_NULL = {
    "/hunter/sync": {"InvalidClientHunterIdList", "InvalidSaveSlotInfoList"}, "/delivery_data/get": {"ExParamsInfo"},
    "/hunter/profile/update": {"SignedHeaders"}, "/hunter/character_creation/upload": {"SignedHeaders"},
    "/quest/session/start": {"QuestSessionId"}, "/ranking/quest_time/session/start": {"RankingSessionId"},
}
# Refused, because the answer needs a name or an address nobody can give offline
ERRORS = set("""
/auth/register /circle/create /circle/house/download /circle/house/poogie_get /circle/house/room_service_download /circle/house/room_service_upload
/circle/house/upload /circle/info /circle/info_by_short_id /circle/invite /circle/join_request /circle/leader_info_get /circle/new_leader_accept
/crash_report/metadata /crash_report/upload_status /crash_report/upload_url /follow /follow/delete /friend/request/accept
/hunter/chara_recipe/download /hunter/chara_recipe/upload /hunter/character_creation/get /hunter/house/download /hunter/house/upload /hunter/info_get
/hunter/profile/get /hunter/search_by_id /hunter/search_by_short_id /link_party/recruit/join /link_party/recruit_board/create
/link_party/recruit_board/session_join /lobby/auto_join /lobby/circle/join /lobby/dummy/touch /lobby/friend/jump /lobby/join /lobby/private/create /quest/session/join
/quest/signal/auto_join
""".split())
NUMBERS = {"Int16", "Int32", "Int64", "UInt16", "UInt32", "UInt64", "Byte"}


def differences(value, shape, where=""):
    """What stays null in the game, or cannot be read. A number left out is 0, and a name the game does not know is dropped."""
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            return [(where, "null" if value is None else "not a map")]
        found = []
        for k, s in shape.items():
            if k in value:
                found += differences(value[k], s, f"{where}.{k}")
            elif isinstance(s, (dict, list)) or s in ("String", "Byte[]"):
                found.append((f"{where}.{k}", "missing"))
        return found
    if isinstance(shape, list):
        if not isinstance(value, list):
            return [(where, "not a list")]
        return [x for i, v in enumerate(value) for x in differences(v, shape[0], f"{where}[{i}]")]
    if shape == "String":
        good = isinstance(value, str)
    elif shape == "Boolean":
        good = isinstance(value, bool)
    elif shape in NUMBERS or shape.startswith("Enum:"):
        good = isinstance(value, int) and not isinstance(value, bool)
    elif shape == "Nullable":
        good = value is None            # the only one used here: no record
    else:
        good = value is not None
    return [] if good else [(where, f"{value!r} is not {shape}")]


class Server:
    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stub_test_"))
        shutil.copytree(KIT / "_b/stub", self.tmp / "_b/stub", ignore=shutil.ignore_patterns("__pycache__"))
        (self.tmp / "_b/tools").mkdir()
        shutil.copy(KIT / "_b/tools/kitlang.py", self.tmp / "_b/tools")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proc = subprocess.Popen([sys.executable, "-B", str(self.tmp / "_b/stub/stub_server.py"), "--host", "127.0.0.1", "--port", str(self.port), "--no-tls"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                return self
            except OSError:
                time.sleep(0.1)
        raise SystemExit("the server did not start")

    def __exit__(self, *_):
        self.proc.terminate()
        self.proc.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ask(self, host, path, method="GET", body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method, headers={"Host": host, "Connection": "close"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def json(self, host, path):
        status, data = self.ask(host, path)
        assert status == 200, (path, status)
        return json.loads(data.decode("utf-8"))


LANGUAGES = ("ko", "en", "zh-hans", "zh-hant", "ja", "fr", "pt-br")
CONSENT = ("app", "consent_type", "consent_version", "language", "subject", "content", "button_agree", "button_disagree")


def hangul(s):
    return any("\uac00" <= c <= "\ud7a3" for c in s)


def han(s):
    return any("\u4e00" <= c <= "\u9fff" for c in s)


def consent_page(s):
    """What a new user goes through: countries -> restrictions -> documents -> the page itself. No link = a crash."""
    for lang in LANGUAGES:
        countries = s.json(MTM, f"/v1/consent/countries/{lang}")["countries"]
        assert countries and all(set(c) == {"code", "name"} and len(c["code"]) == 2 and c["name"] for c in countries), (lang, countries)
        # "" is what the game sends for someone who chose a country while its name was wrong here (up to 1.3.0)
        for code in [c["code"] for c in countries] + ["", "BR", "NO_DATA"]:
            r = s.json(MTM, f"/v1/consent/restrictions/{code}")
            # An age above 0 asks for the parents' consent, because the birthday is never asked here
            assert (r["needs_verification"], r["needs_age_confirmation"], r["consent_age"]) == (False, False, 0) and "country" in r, r
            docs = s.json(MTM, "/v1/consent/documents/EAR-BX-WW/" + (code + "/" if code else "") + f"{lang}/over")
            assert docs["title_name"] and docs["language"] and len(docs["documents"]) == 1, docs
            doc = docs["documents"][0]
            # The version is kept in the save: another one asks everyone again
            assert doc["consent_type"] == "analysis" and doc["consent_version"] == 1 and doc["required"] is True, doc
            assert doc["content_url"].startswith(f"https://{HJM}/"), doc
            page = s.json(HJM, doc["content_url"][len(f"https://{HJM}"):])
            assert all(page.get(k) for k in CONSENT) and page["consent_version"] == 1, (lang, code, page)
            assert page["button_links"] and all(x["url"].startswith("https://") and len(x["url"]) < 100 and x["text"] for x in page["button_links"]), page
            text = json.dumps([page, countries], ensure_ascii=False)
            assert hangul(text) == (lang == "ko") and han(text) == lang.startswith("zh"), (lang, code, text)


def texts(o):
    """Every text in an answer, also the base64 inside it (custom_property is JSON in base64)."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from texts(bytes.fromhex(v).decode("latin-1") if k == "__raw_hex" else v)
    elif isinstance(o, list):
        for v in o:
            yield from texts(v)
    elif isinstance(o, str):
        yield o
        for part in re.findall(r"[A-Za-z0-9+/_-]{40,}", o):
            try:
                yield base64.urlsafe_b64decode(part.replace("+", "-").replace("/", "_") + "=" * (-len(part) % 4)).decode("latin-1")
            except ValueError:
                pass


def stays_here(s):
    """No answer sends the game to an address that does not come back to this server (up to 1.3.0: the analysis log, to Google).
    EAR-P-WW is the main game's own record, which the beta never asks for. button_links is opened by the user in a browser."""
    hosts = (KIT / "_b/tools/hosts_file.ps1").read_text(encoding="utf-8-sig")
    ours = set(re.findall(r'"([a-z0-9.-]+)"', re.search(r"\$domains = @\((.*?)\n\)", hosts, re.S)[1]))
    assert len(ours) == 14, ours
    served = re.search(r"\nDOMAINS = \[(.*?)\n\]", (KIT / "_b/stub/stub_server.py").read_text(encoding="utf-8"), re.S)[1]
    made = re.search(r"\nDOMAINS = \[(.*?)\n\]", (KIT / "_b/certs/make_certs.py").read_text(encoding="utf-8"), re.S)[1]
    for names in (served, made):
        assert set(re.findall(r'"([^"]+)"', names)) == ours, "the server has a certificate for other names than hosts sends to it"
    routes = json.loads((KIT / "_b/stub/routes.json").read_text(encoding="utf-8"))
    seen, bad = set(), set()
    for host, paths in routes.items():
        for path, methods in paths.items():
            if path.startswith("/systems/EAR-P-WW/"):
                continue
            for answer in methods.values():
                body = answer.get("body")
                if isinstance(body, dict):
                    body = {k: v for k, v in body.items() if k != "button_links"}
                for text in texts(body):
                    for name in re.findall(r"(?:https?|wss?)://([A-Za-z0-9.-]+)", text):
                        seen.add(name)
                        if name not in ours:
                            bad.add(f"{host}{path}: {name}")
    assert not bad, "\n  " + "\n  ".join(sorted(bad))
    assert {API, "notify.obt.wilds.monsterhunter.com"} <= seen, f"the search missed custom_property: {seen}"
    # Written in the exe: the login event for the advertising statistics, sent for everyone who chose "Agree"
    assert INGEST in ours and s.ask(INGEST, "/events", "POST", b'{"type":"login"}') == (200, b"{}")
    # The game sends one record at a time and takes 200 as sent; it does not read the answer
    url = urllib.parse.urlsplit(s.json(HJM, "/systems/EAR-BX-WW/00010000/system.json")["tmr"])
    assert url.scheme == "https" and url.port is None and routes[url.hostname][url.path]["POST"]["status"] == 200, url
    assert s.ask(url.hostname, url.path, "POST", b'{"messages":[]}') == (200, b"{}")


def nobody(s):
    """The answers were recorded from a real login, so what tells who and where that person was must not be in them.
    Only what the game does not decide anything by is replaced. It does compare or keep sub (a new token must have the same one), UserId, cc, the names
    and the ids of the hunter (tools/beta_save.py writes the same ids into the save): these stay. Prints places, never values."""
    routes = json.loads((KIT / "_b/stub/routes.json").read_text(encoding="utf-8"))
    bad, tokens = [], []
    for host, paths in routes.items():
        for path, methods in paths.items():
            for method, answer in methods.items():
                where = f"{method} {host}{path}"
                for text in texts(answer):
                    if re.search(r"(?<!\d)7656119\d{10}(?!\d)", text):
                        bad.append(f"{where}: a Steam account number")
                    if re.search(r"[A-Za-z0-9][\w.+-]+@[A-Za-z0-9-]+\.(?:[a-z]{2,6}\.)?[a-z]{2,6}\b", text):
                        bad.append(f"{where}: a mail address")
                    for n in re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", text):
                        try:
                            public = ipaddress.ip_address(n).is_global
                        except ValueError:
                            continue
                        if public:
                            bad.append(f"{where}: a public network address")
                    if re.match(r'\{"iss":', text):
                        t = json.loads(text)
                        tokens.append(t)
                        if set(t["sid"]) != {"0"}:
                            bad.append(f"{where}: sid of the token")
                        bad += [f"{where}: {k} of the token" for k in ("lat", "lng") if abs(t[k]) >= 1]
    assert not bad, f"{len(bad)}\n  " + "\n  ".join(sorted(set(bad)))
    assert len(tokens) == 2, "the search missed the tokens"
    for t in tokens:
        # What the game's reader takes: a text of 17 digits, and numbers with a point (an integer is another type to it)
        assert isinstance(t["sid"], str) and len(t["sid"]) == 17 and isinstance(t["lat"], float) and isinstance(t["lng"], float)
    login = msgpack.unpackb(s.ask(API, "/auth/login", "POST", b"\x80")[1])
    assert len({(t["sub"], t["aud"], t["cc"]) for t in tokens}) == 1 and login["UserId"] == tokens[0]["aud"], "the answers are of different accounts"
    # Only copied into the record for the advertising statistics, but as a text of this form
    assert ipaddress.ip_address(login["IpAddress"]) in ipaddress.ip_network("198.51.100.0/24"), "IpAddress is not one for documents"
    assert login["IpAddressHash"] == hashlib.sha256(login["IpAddress"].encode()).hexdigest(), "IpAddressHash is not of this IpAddress"
    assert login["SubHash"] == hashlib.sha256(tokens[0]["sub"].encode()).hexdigest(), "SubHash is not of this sub"


def shapes(s):
    """Every address of the game server, also the ones routes.json does not have. An answer other than 200 is not read:
    the game shows an error and goes on (all 58 readers look at the error or at 200 first; the rankings do not, so they need a list)."""
    routes = json.loads((KIT / "_b/stub/routes.json").read_text(encoding="utf-8"))[API]
    bad = []
    for path, shape in SHAPES.items():
        for method in routes.get(path, ["POST"]):
            status, data = s.ask(API, path, method, b"\x80" if method == "POST" else None)
            if status == 200 and path == "/lobby/auto_join":
                bad.append(f"{method} {path}: the game takes the first of the list, an empty one crashes too")
            elif status == 200:
                bad += [f"{method} {path} {w}: {d}" for w, d in differences(msgpack.unpackb(data, strict_map_key=False), shape)
                        if w[1:] not in MAY_BE_NULL.get(path, ())]
            elif path.startswith("/ranking/") or path not in ERRORS:
                bad.append(f"{method} {path}: {status}")
    assert not bad, f"{len(bad)}\n  " + "\n  ".join(bad)


CASES = [consent_page, stays_here, nobody, shapes]


def main():
    failed = 0
    with Server() as s:
        for case in CASES:
            try:
                case(s)
                print("PASS", case.__name__)
            except (AssertionError, KeyError, ValueError) as e:
                failed += 1
                print("FAIL", case.__name__, type(e).__name__, str(e)[:6000])
    print(f"{len(CASES) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
