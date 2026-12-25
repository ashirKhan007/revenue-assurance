from streamlit.testing.v1 import AppTest

from revenue_assurance.config import PROJECT_ROOT
from revenue_assurance.pipeline import DATA_END_DATE, run

SCREEN = str(PROJECT_ROOT / "src" / "revenue_assurance" / "dashboard.py")


def open_screen(database, monkeypatch):
    for name, value in database.as_env().items():
        monkeypatch.setenv(name, value)
    app = AppTest.from_file(SCREEN, default_timeout=20)
    app.run()
    assert not app.exception
    return app


def test_screen_explains_an_empty_database(database, monkeypatch):
    assert "Run the pipeline first" in open_screen(database, monkeypatch).info[0].value


def test_totals_and_filters(database, files, monkeypatch):
    run(database, files.folder, DATA_END_DATE, check_olist_totals=False)
    app = open_screen(database, monkeypatch)
    # o2 (55.00) is overdue and o3 (80.00) is canceled. o4 is a mismatch, so not exposure.
    assert [m.value for m in app.metric] == ["R$135.00", "3", "0"]
    assert set(app.dataframe[0].value["Order or seller"]) == {"o2", "o3", "o4"}
    app.sidebar.text_input[0].set_value("o4").run()
    assert list(app.dataframe[0].value["Order or seller"]) == ["o4"]
    app.sidebar.text_input[0].set_value("nothing").run()
    assert app.info[0].value == "No case matches these filters."
