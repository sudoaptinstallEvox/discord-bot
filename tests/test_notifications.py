## By j6hf - test_notifications.py
## Pas de betises avec mon bot

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from cogs.notifications import (
    NotificationsCog,
    _remplacer_variables,
    lire_entrees_youtube,
    normaliser_chaine_youtube,
    normaliser_login_twitch,
    videos_youtube_non_vues,
)


class NotificationSourceTests(unittest.TestCase):
    def test_youtube_channel_id_accepts_id_and_channel_url(self):
        channel_id = "UC" + "a" * 22

        self.assertEqual(normaliser_chaine_youtube(channel_id), channel_id)
        self.assertEqual(
            normaliser_chaine_youtube(f"https://www.youtube.com/channel/{channel_id}"),
            channel_id,
        )

    def test_youtube_channel_rejects_non_channel_urls(self):
        for value in (
            "https://youtube.com/@creator",
            "https://youtube.com.evil.test/channel/UC" + "a" * 22,
            "http://www.youtube.com/channel/UC" + "a" * 22,
            "not-a-channel-id",
        ):
            with self.subTest(value=value):
                self.assertIsNone(normaliser_chaine_youtube(value))

    def test_twitch_login_accepts_username_or_channel_url(self):
        self.assertEqual(normaliser_login_twitch("Streamer_One"), "streamer_one")
        self.assertEqual(
            normaliser_login_twitch("https://www.twitch.tv/Streamer_One"),
            "streamer_one",
        )

    def test_twitch_login_rejects_foreign_or_nested_urls(self):
        for value in (
            "https://twitch.tv.evil.test/streamer",
            "http://twitch.tv/streamer",
            "https://twitch.tv/directory/category/games",
            "bad name",
        ):
            with self.subTest(value=value):
                self.assertIsNone(normaliser_login_twitch(value))

    def test_message_templates_replace_only_known_tokens(self):
        self.assertEqual(
            _remplacer_variables(
                "{video.author}: {video.title} {video.url} {unknown}",
                {
                    "video.author": "Creator",
                    "video.title": "New upload",
                    "video.url": "https://youtube.com/watch?v=1",
                },
            ),
            "Creator: New upload https://youtube.com/watch?v=1 {unknown}",
        )

    def test_youtube_feed_parses_multiple_entries_and_thumbnail_urls(self):
        body = """\
        <feed xmlns="http://www.w3.org/2005/Atom"
              xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry>
            <yt:videoId>new-video</yt:videoId>
            <title>New video</title>
            <author><name>Creator</name></author>
            <link rel="alternate" href="https://youtube.com/watch?v=new-video"/>
          </entry>
          <entry>
            <yt:videoId>older-video</yt:videoId>
            <title>Older video</title>
            <author><name>Creator</name></author>
          </entry>
        </feed>
        """

        entries = lire_entrees_youtube(body)

        self.assertEqual([entry["id"] for entry in entries], ["new-video", "older-video"])
        self.assertEqual(entries[0]["title"], "New video")
        self.assertEqual(entries[0]["author"], "Creator")
        self.assertEqual(entries[0]["thumbnail"], "https://i.ytimg.com/vi/new-video/hqdefault.jpg")
        self.assertEqual(entries[1]["url"], "https://www.youtube.com/watch?v=older-video")

    def test_youtube_notifications_send_backlog_oldest_first_without_replaying_old_feed(self):
        entries = [{"id": video_id} for video_id in ("new", "middle", "last_seen")]

        self.assertEqual(
            [entry["id"] for entry in videos_youtube_non_vues(entries, "last_seen")],
            ["middle", "new"],
        )
        self.assertEqual(
            [entry["id"] for entry in videos_youtube_non_vues(entries, "expired_cursor")],
            ["new"],
        )
        self.assertEqual(videos_youtube_non_vues(entries, None), [])


class YoutubePollingTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_poll_sets_a_baseline_without_announcing_old_videos(self):
        cog = NotificationsCog.__new__(NotificationsCog)
        cog._youtube_entries = AsyncMock(return_value=[{"id": "latest"}])
        cog._send_notification = AsyncMock()
        source = {"source": "UC" + "a" * 22, "last_item_id": None}

        modified = await cog._poll_youtube_source(SimpleNamespace(), source)

        self.assertTrue(modified)
        self.assertEqual(source["last_item_id"], "latest")
        cog._send_notification.assert_not_awaited()

    async def test_failed_video_retries_without_skipping_later_backlog(self):
        cog = NotificationsCog.__new__(NotificationsCog)
        cog._youtube_entries = AsyncMock(return_value=[
            {"id": "new", "url": "url-new", "title": "New", "author": "Creator", "thumbnail": "thumb-new"},
            {"id": "middle", "url": "url-middle", "title": "Middle", "author": "Creator", "thumbnail": "thumb-middle"},
            {"id": "last-seen", "url": "url-old", "title": "Old", "author": "Creator", "thumbnail": "thumb-old"},
        ])
        cog._send_notification = AsyncMock(side_effect=[True, False])
        source = {"source": "UC" + "a" * 22, "last_item_id": "last-seen"}

        modified = await cog._poll_youtube_source(SimpleNamespace(), source)

        self.assertTrue(modified)
        self.assertEqual(source["last_item_id"], "middle")
        self.assertEqual(
            [call.args[2] for call in cog._send_notification.await_args_list],
            ["url-middle", "url-new"],
        )

        cog._send_notification = AsyncMock(return_value=True)
        modified = await cog._poll_youtube_source(SimpleNamespace(), source)

        self.assertTrue(modified)
        self.assertEqual(source["last_item_id"], "new")
        cog._send_notification.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
