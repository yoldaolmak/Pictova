from src.services.wordpress import _extract_available_headings, _insert_block_after_heading


def _heading_content(tail: str) -> str:
    return '<!-- wp:heading {"level":3} -->\n' "<h3>Demirkazık Tepesi</h3>\n" "<!-- /wp:heading -->\n" f"{tail}"


def test_heading_insertion_does_not_treat_distant_image_as_nearby():
    content = _heading_content(
        "<!-- wp:paragraph --><p>Birinci paragraf</p><!-- /wp:paragraph -->\n"
        "<!-- wp:paragraph --><p>İkinci paragraf</p><!-- /wp:paragraph -->\n"
        '<!-- wp:image {"id":9} --><figure><img class="wp-image-9"/></figure><!-- /wp:image -->'
    )

    updated = _insert_block_after_heading(
        content,
        heading_text="Demirkazık Tepesi",
        heading_level=3,
        block_html="NEW-IMAGE",
    )

    assert updated != content
    assert updated.index("NEW-IMAGE") < updated.index("Birinci paragraf")


def test_heading_insertion_still_blocks_image_after_one_paragraph():
    content = _heading_content(
        "<!-- wp:paragraph --><p>Tek paragraf</p><!-- /wp:paragraph -->\n"
        '<!-- wp:image {"id":9} --><figure><img class="wp-image-9"/></figure><!-- /wp:image -->'
    )

    updated = _insert_block_after_heading(
        content,
        heading_text="Demirkazık Tepesi",
        heading_level=3,
        block_html="NEW-IMAGE",
    )

    assert updated == content


def test_previous_peer_heading_image_does_not_block_next_section():
    content = (
        "<!-- wp:heading --><h2>Uçhisar Kalesi</h2><!-- /wp:heading -->"
        '<!-- wp:image {"id":71} --><figure><img class="wp-image-71"/></figure><!-- /wp:image -->'
        "<!-- wp:paragraph --><p>Uçhisar bölümü açıklaması</p><!-- /wp:paragraph -->"
        "<!-- wp:heading --><h2>Avanos Çömlekçiliği</h2><!-- /wp:heading -->"
        "<!-- wp:paragraph --><p>Avanos bölümü açıklaması</p><!-- /wp:paragraph -->"
    )

    available = _extract_available_headings(content)
    assert {"text": "Avanos Çömlekçiliği", "level": 2} in available
    assert {"text": "Uçhisar Kalesi", "level": 2} not in available

    updated = _insert_block_after_heading(
        content,
        heading_text="Avanos Çömlekçiliği",
        heading_level=2,
        block_html=('<!-- wp:image {"id":72} -->' '<figure><img class="wp-image-72"/></figure><!-- /wp:image -->'),
    )

    assert updated != content
    assert updated.index("wp-image-72") > updated.index("Avanos Çömlekçiliği")
    assert updated.index("wp-image-72") < updated.index("Avanos bölümü açıklaması")
    assert _extract_available_headings(updated) == []


def test_image_after_parent_h2_still_blocks_immediate_h3_child():
    content = (
        "<!-- wp:heading --><h2>Gezilecek Yerler</h2><!-- /wp:heading -->"
        '<!-- wp:image {"id":71} --><figure><img class="wp-image-71"/></figure><!-- /wp:image -->'
        "<!-- wp:paragraph --><p>Genel açıklama</p><!-- /wp:paragraph -->"
        '<!-- wp:heading {"level":3} --><h3>Uçhisar Kalesi</h3><!-- /wp:heading -->'
        "<!-- wp:paragraph --><p>Kaleye dair ayrıntı</p><!-- /wp:paragraph -->"
    )

    assert (
        _insert_block_after_heading(
            content,
            heading_text="Uçhisar Kalesi",
            heading_level=3,
            block_html="SECOND-IMAGE",
        )
        == content
    )
    assert {"text": "Uçhisar Kalesi", "level": 3} not in _extract_available_headings(content)


def _section(heading: str, *, image: bool = False, level: int = 2) -> str:
    picture = '<!-- wp:image {"id":9} --><figure><img class="wp-image-9"/></figure><!-- /wp:image -->' if image else ""
    return (
        f'<!-- wp:heading {{"level":{level}}} --><h{level}>{heading}</h{level}><!-- /wp:heading -->{picture}'
        "<!-- wp:paragraph --><p>Birinci paragraf</p><!-- /wp:paragraph -->"
        "<!-- wp:paragraph --><p>İkinci paragraf</p><!-- /wp:paragraph -->"
    )


def _placed_under(content: str, heading: str, level: int | None = 2) -> int | None:
    """The position of the heading, counted from 0, that got the image; None when nothing was written."""
    updated = _insert_block_after_heading(content, heading_text=heading, heading_level=level, block_html="NEW-IMAGE")
    if updated == content:
        return None
    assert updated.replace("\n\nNEW-IMAGE", "") == content
    return updated[: updated.index("NEW-IMAGE")].count("<!-- /wp:heading -->") - 1


def test_image_goes_under_the_exact_heading_and_not_an_earlier_one_that_contains_its_name():
    content = _section("Galata Kulesi Çevresi") + _section("<strong>Galata&nbsp;Kulesi</strong>")

    assert _placed_under(content, "Galata Kulesi") == 1
    assert _placed_under(content, "Galata Kulesi", level=None) == 1
    assert _placed_under(content, "Galata Kulesi Çevresi") == 0


def test_occupied_exact_heading_does_not_pass_the_image_on_to_a_similar_one():
    occupied = _section("Galata Kulesi", image=True)

    assert _placed_under(occupied + _section("Galata Kulesi Çevresi"), "Galata Kulesi") is None
    assert _placed_under(_section("Galata Kulesi Çevresi") + occupied, "Galata Kulesi") is None
    # A second heading with the same name is an exact one too.
    assert _placed_under(occupied + _section("Galata Kulesi"), "Galata Kulesi") == 1


def test_without_an_exact_heading_a_containing_one_still_gets_the_image():
    assert _placed_under(_section("Giriş") + _section("1. Galata Kulesi"), "Galata Kulesi") == 1
    assert _placed_under(_section("1. Galata Kulesi", image=True) + _section("Galata Kulesi Çevresi"), "Galata Kulesi") == 1
    # The exact name at another level, or inside a code sample, is not the requested heading.
    other_level = _section("Galata Kulesi", level=3) + _section("Galata Kulesi Çevresi")
    assert _placed_under(other_level, "Galata Kulesi") == 1
    sample = f"<!-- wp:html -->{_section('Galata Kulesi')}<!-- /wp:html -->" + _section("Galata Kulesi Çevresi")
    assert _placed_under(sample, "Galata Kulesi") == 1
    assert _placed_under(_section("Giriş"), "Galata Kulesi") is None
