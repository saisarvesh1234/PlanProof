from streamlit.testing.v1 import AppTest

from planproof.store import Store


def test_flow(tmp_path, monkeypatch):
    from pathlib import Path

    app = Path(__file__).resolve().parents[1] / "app.py"
    (tmp_path / ".streamlit").mkdir()
    (tmp_path / ".streamlit/config.toml").write_text(
        '[server]\naddress = "127.0.0.1"\n'
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PLANPROOF_CSV", raising=False)
    monkeypatch.setenv("PLANPROOF_MODE", "local")
    path = tmp_path / "history.sqlite"
    monkeypatch.setenv("PLANPROOF_DB", str(path))
    monkeypatch.setenv("PLANPROOF_PORT", "1")
    at = AppTest.from_file(str(app), default_timeout=90).run()

    def click(label):
        next(b for b in at.button if b.label == label).click().run()
        assert not at.exception

    assert not at.exception
    shock = next(s for s in at.slider if s.label == "Topic shock strength")
    assert shock.value == 0.45
    at.number_input[0].set_value(5000)
    click("Build spending plan")
    assert at.error
    at.number_input[0].set_value(1000000)
    click("Build spending plan")
    assert len(at.metric) == 4
    assert Store(path).labels()[1] == "Sunscreen"
    assert Store(path).get(1).plan.assumptions.shock == 0.45
    assert len(at.get("plotly_chart")) == 3
    at.segmented_control(key="split1").set_value("Topic").run()
    at.segmented_control(key="rank1").set_value("Views").run()
    assert not at.exception and len(at.metric) == 4
    at.text_input[-1].set_value("Why did you reject C183?")
    click("Apply or explain")
    assert any("C183" in i.value for i in at.info)
    at.text_input[-1].set_value("Cut the budget to ₹6,00,000")
    click("Apply or explain")
    assert Store(path).get(2).plan.brief.budget == 600000
    click("Compare three plans")
    assert any(b.label == "Use Conservative" for b in at.button)
    click("Simulate and recover")
    assert any(b.label == "Save recovery mix" for b in at.button)
    assert len(Store(path).versions()) == 2
    click("Approve this version")
    assert Store(path).get(2).approved
    assert len(at.get("download_button")) == 3
    click("New campaign")
    click(next(b.label for b in at.button if "v2" in b.label))
    assert at.success

    click("New campaign")
    at.slider[0].set_value(1.0)

    def unavailable(plan):
        raise ValueError("Missing font")

    with monkeypatch.context() as context:
        context.setattr("planproof.reports.pdf", unavailable)
        click("Build spending plan")
        assert len(at.get("download_button")) == 2
        assert any("PDF unavailable" in w.value for w in at.warning)
        assert any("0 of 1,500 scenarios" in m.value for m in at.markdown)
    at.run()
    assert len(at.get("download_button")) == 3
    at.number_input[0].set_value(500000).run()
    assert next(b for b in at.button if b.label == "Approve this version").disabled

    click("New campaign")
    window = next(w for w in at.selectbox if w.label == "Planning window")
    window.select_index(1).run()
    at.text_area[0].set_value("Launch gaming audio for students with 6 lakh")
    click("Plan from my sentence")
    click("Reveal later outcomes")
    assert any("for followers" in w.value for w in at.markdown)
    at.text_input[-1].set_value("Reduce budget by 20%")
    click("Apply or explain")
    assert Store(path).get(5).plan.brief.budget == 480000
    at.text_input[-1].set_value("undo")
    click("Apply or explain")
    assert Store(path).get(6).plan.brief.budget == 600000

    click("New campaign")
    at.text_area[0].set_value(
        "Gaming headset without violent or adult content. Topic shock of 0.5."
        "With a budget of 700000.expecting a taget veiw of 925000."
        "No other promotions in the same video. Esports too."
    )
    click("Plan from my sentence")
    campaign = Store(path).get(7).plan
    assert campaign.brief.target == 925000 and campaign.brief.budget == 700000
    assert campaign.assumptions.shock == 0.5 and campaign.brief.exclusive_video
    assert any("No other promotions" in note.value for note in at.warning)
    assert not next(b for b in at.button if b.label == "Approve this version").disabled

    # The manual button must consume the same amounts as the sentence preview.
    click("New campaign")
    at.text_area[0].set_value(
        "Promote a budget gaming headset without violent or adult content.with a budget of 7 lakh for10 million views.there shouldn't be any other promotions in the same video.it can come under esports too"
    ).run()
    assert at.number_input[0].value == 700000
    assert at.number_input[1].value == 10000000
    at.number_input[0].set_value(1000000).run()
    assert next(b for b in at.button if b.label == "Build spending plan").disabled
    at.number_input[0].set_value(700000).run()
    click("Build spending plan")
    plan = Store(path).get(8).plan
    assert plan.brief.budget == 700000 and plan.brief.target == 10000000
    assert plan.chosen.spend <= 700000 and plan.brief.exclusive_video
    assert set(plan.brief.topics) == {"gaming", "headset", "esports"}
    at.text_input[-1].set_value("Cut budget to 6 lakh")
    click("Apply or explain")
    assert at.number_input[0].value == 600000
    assert not next(b for b in at.button if b.label == "Approve this version").disabled

    click("New campaign")
    at.text_area[0].set_value("Promote a gaming headset for ten million views.").run()

    def blocked(label):
        return next(b for b in at.button if b.label == label).disabled

    assert blocked("Plan from my sentence") and blocked("Build spending plan")
    at.text_area[0].set_value("Gaming. Budget six or seven lakh.").run()
    assert blocked("Plan from my sentence")
    assert any(
        "amount" in item.value or "single" in item.value or "budget" in item.value
        for item in at.warning
    )
    at.text_area[0].set_value(
        "I have seven lakhs to promote an affordable gaming headset. I want around ten million views. Avoid creators who promote betting. Prefer small esports creators, but allow one popular creator if necessary. Make sure our product is the only promotion in the video."
    ).run()
    assert at.number_input[0].value == 700000
    assert at.number_input[1].value == 10000000
    assert not any(
        c.label.startswith("Continue without enforcing") for c in at.checkbox
    )
    assert any("At most one creator with 50,000" in c.value for c in at.caption)
    assert not blocked("Plan from my sentence") and not blocked("Build spending plan")
    click("Plan from my sentence")
    last = Store(path).get(10).plan
    assert last.brief.prefer_small and last.brief.exclusive_video
    assert last.brief.limit_popular
    assert (
        sum(c.followers >= 50000 and c.creator in last.chosen.posts for c in last.pool)
        <= 1
    )
    assert last.brief.avoid == ["betting"]
    assert (
        last.chosen.spend <= last.brief.budget == 700000
        and last.brief.target == 10000000
    )

    at.text_input[-1].set_value(
        "I don't like the most expensive creator. Replace them without increasing my budget."
    )
    click("Apply or explain")
    assert not at.error and len(Store(path).versions()) == 10
    click("Use this preview")
    updated = Store(path).get(11).plan
    assert updated.brief.budget == last.brief.budget
    assert updated.chosen.spend <= last.chosen.spend
    assert len(updated.chosen.posts.keys() - last.chosen.posts.keys()) == 1
    (removed,) = last.chosen.posts.keys() - updated.chosen.posts.keys()
    assert removed in updated.brief.exclude and updated.brief.limit_popular
    assert Store(path).get(10).plan == last
