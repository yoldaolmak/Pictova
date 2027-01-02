from __future__ import annotations

from src.pictova.engine import search as main


def _row(source_id: str, *, created_at: str, latitude: float, longitude: float) -> dict:
    return {
        "source_id": source_id,
        "source_path": f"/{source_id}.jpg",
        "created_at": created_at,
        "latitude": latitude,
        "longitude": longitude,
        "people_json": "[]",
        "apple_labels_json": "[]",
    }


def test_select_diverse_rows_suppresses_capture_bursts(monkeypatch):
    monkeypatch.setattr(main.Path, "exists", lambda _path: False)
    rows = [
        _row("burst-a", created_at="2026-06-17T13:27:18+03:00", latitude=38.6476, longitude=26.5119),
        _row("burst-b", created_at="2026-06-17T13:27:40+03:00", latitude=38.6477, longitude=26.5118),
        _row("later", created_at="2026-06-17T15:30:00+03:00", latitude=38.6477, longitude=26.5118),
    ]

    selected = main._select_diverse_rows(rows, 3)

    assert [row["source_id"] for row in selected] == ["burst-a", "later"]


def test_select_diverse_rows_suppresses_visual_near_duplicates(monkeypatch):
    monkeypatch.setattr(main.Path, "exists", lambda _path: True)
    hashes = {"/same-a.jpg": 0, "/same-b.jpg": 3, "/different.jpg": (1 << 64) - 1}
    monkeypatch.setattr(main, "_perceptual_hash", lambda path: hashes[path])
    rows = [
        _row("same-a", created_at="2026-06-17T10:00:00+03:00", latitude=38.60, longitude=26.50),
        _row("same-b", created_at="2026-06-18T10:00:00+03:00", latitude=38.61, longitude=26.51),
        _row("different", created_at="2026-06-19T10:00:00+03:00", latitude=38.62, longitude=26.52),
    ]

    selected = main._select_diverse_rows(rows, 3)

    assert [row["source_id"] for row in selected] == ["same-a", "different"]


def test_real_perceptual_hash_abstains_on_uninformative_images(tmp_path):
    from PIL import Image

    rows = []
    for i, color in enumerate(((255, 0, 0), (0, 255, 0), (0, 0, 255))):
        name = f"flat-{i}"
        path = tmp_path / f"{name}.png"
        Image.new("RGB", (90, 80), color).save(path)
        row = _row(name, created_at=f"2026-06-{17+i}T10:00:00+03:00", latitude=38.60, longitude=26.50)
        row["source_path"] = str(path)
        rows.append(row)
    assert [main._perceptual_hash(row["source_path"]) for row in rows] == [None] * 3
    assert [row["source_id"] for row in main._select_diverse_rows(rows, 3)] == ["flat-0", "flat-1", "flat-2"]


def test_real_perceptual_hash_preserves_informative_duplicate_control(tmp_path):
    from PIL import Image

    rows = []
    for i, inverse in enumerate((False, False, True)):
        name = f"stripe-{i}"
        path = tmp_path / f"{name}.png"
        im = Image.new("RGB", (90, 80))
        im.putdata([(255, 255, 255) if (x // 10) % 2 == int(inverse) else (0, 0, 0) for y in range(80) for x in range(90)])
        im.save(path)
        row = _row(name, created_at=f"2026-06-{17+i}T10:00:00+03:00", latitude=38.60, longitude=26.50)
        row["source_path"] = str(path)
        rows.append(row)
    a, b, c = [main._perceptual_hash(row["source_path"]) for row in rows]
    assert a is not None and a == b and c is not None and (a ^ c).bit_count() > 8
    assert [row["source_id"] for row in main._select_diverse_rows(rows, 3)] == ["stripe-0", "stripe-2"]


def test_hero_score_reads_sqlite_style_rows_without_get():
    class Row:
        def __init__(self, values):
            self.values = values

        def __getitem__(self, key):
            return self.values[key]

    row = Row({
        "quality_score": 0.9,
        "filename": "",
        "title": "",
        "description": "",
        "location": "",
        "activity": "travel",
        "summary": "",
        "ai_keywords_json": '["karaburun", "ege denizi"]',
        "orientation": "landscape",
        "scene": "coast",
    })

    assert main._hero_score(row, {"title": "Karaburun Gezi Rehberi", "slug": ""}) > 3


def test_select_diverse_rows_excludes_people_unless_requested(monkeypatch):
    monkeypatch.setattr(main.Path, "exists", lambda _path: False)
    person = _row("person", created_at="2026-06-17T10:00:00+03:00", latitude=38.60, longitude=26.50)
    person["people_json"] = '["Known Person"]'
    coast = _row("coast", created_at="2026-06-17T11:00:00+03:00", latitude=38.61, longitude=26.51)

    assert [row["source_id"] for row in main._select_diverse_rows([person, coast], 2)] == ["coast"]
    assert [
        row["source_id"]
        for row in main._select_diverse_rows([person, coast], 2, allow_people=True)
    ] == ["person", "coast"]


def test_semantic_search_keeps_direct_place_matches_before_aliases(tmp_path, monkeypatch):
    # Public heading metadata is enough to exercise the index contract; no
    # private photos, GPS, or publishing dependencies are used.
    import sqlite3

    db = tmp_path / "visual_memory.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE asset_index (source_path TEXT, filename TEXT, quality_score REAL,"
            " selection_score REAL, activity TEXT, scene TEXT, location TEXT, city TEXT,"
            " state_province TEXT, country TEXT, title TEXT, description TEXT, summary TEXT,"
            " orientation TEXT, ai_keywords_json TEXT, source_id TEXT, created_at TEXT,"
            " latitude REAL, longitude REAL, vision_scan_status TEXT, people_json TEXT,"
            " apple_labels_json TEXT, vision_labels_json TEXT, is_personal INT)"
        )
        conn.execute(
            "CREATE VIRTUAL TABLE asset_search USING fts5("
            "source_id UNINDEXED, document, tokenize='unicode61')"
        )
        entries = [
            ("direct", "Çarıklı Kilise Kapadokya", "landmark", 1.0),
            ("both", "Kapadokya Göreme", "landmark", 0.5),
            ("museum", "Göreme açıkhava müzesi", "landmark", 9.0),
            ("park", "Göreme milli parkı", "nature", 8.0),
            ("foreign", "Fethiye tekne turları", "coast", 10.0),
            ("rome", "Roma", "landmark", 10.0),
            ("trastevere", "Roma Trastevere", "landmark", 1.0),
        ]
        for key, title, scene, score in entries:
            conn.execute(
                "INSERT INTO asset_index "
                "(source_id, source_path, title, scene, selection_score, quality_score,"
                " vision_scan_status, is_personal) VALUES (?, ?, ?, ?, ?, ?, 'done', 0)",
                (key, f"/fixture/{key}.jpg", title, scene, score, score),
            )
            conn.execute("INSERT INTO asset_search VALUES (?, ?)", (key, title))
    monkeypatch.setattr(main, "get_visual_memory_db_path", lambda: db)

    assert main.search_semantic_assets("kapadokya", 1) == ["/fixture/direct.jpg"]
    assert main.search_semantic_assets("kapadokya", 4) == [
        "/fixture/direct.jpg", "/fixture/both.jpg", "/fixture/museum.jpg", "/fixture/park.jpg"
    ]
    assert main.search_semantic_assets("kapadokya", 4, "mimari") == [
        "/fixture/direct.jpg", "/fixture/both.jpg", "/fixture/museum.jpg"
    ]
    assert main.search_semantic_assets("Roma Trastevere", 2) == ["/fixture/trastevere.jpg"]

