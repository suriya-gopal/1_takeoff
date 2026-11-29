"""Loading the models when the server starts, and the saved guide embeddings. Models are replaced by stand-ins."""

import tempfile
from pathlib import Path
from unittest import mock

import numpy as np
from django.test import SimpleTestCase, override_settings

from .ai import retrieval, startup
from .test_ai_ask import WordEmbedder

PRELOADS = ("trips.ai.model.preload", "trips.ai.retrieval.preload")


class PreloadGuardTests(SimpleTestCase):
    def run_startup(self, argv, **env):
        """Run the start-up hook as if the process was started with `argv`; returns the two stand-in loaders."""
        with mock.patch("sys.argv", argv), mock.patch.dict("os.environ", env), \
                mock.patch(PRELOADS[0]) as model_load, mock.patch(PRELOADS[1]) as search_load:
            thread = startup.preload_if_serving()
            if thread:
                thread.join(5)
        return model_load, search_load

    def test_tests_and_management_commands_do_not_load_models(self):
        for argv in (["manage.py", "test"], ["manage.py", "migrate"], ["manage.py", "shell"]):
            loaders = self.run_startup(argv)
            self.assertFalse(any(m.called for m in loaders), argv)

    def test_runserver_loads_both_once_in_the_serving_process(self):
        model_load, search_load = self.run_startup(["manage.py", "runserver"], RUN_MAIN="true")
        self.assertEqual((model_load.call_count, search_load.call_count), (1, 1))

    def test_runserver_autoreloader_parent_does_not_load(self):
        loaders = self.run_startup(["manage.py", "runserver"])
        self.assertFalse(any(m.called for m in loaders))
        self.assertTrue(all(m.called for m in self.run_startup(["manage.py", "runserver", "--noreload"])))

    def test_gunicorn_loads(self):
        loaders = self.run_startup(["/venv/bin/gunicorn", "takeoff.wsgi"])
        self.assertTrue(all(m.called for m in loaders))

    @override_settings(AI_PRELOAD=False)
    def test_switch_off_with_ai_preload(self):
        loaders = self.run_startup(["manage.py", "runserver"], RUN_MAIN="true")
        self.assertFalse(any(m.called for m in loaders))

    def test_a_failed_load_does_not_stop_the_server(self):
        with mock.patch("sys.argv", ["manage.py", "runserver", "--noreload"]), \
                mock.patch(PRELOADS[0], side_effect=RuntimeError("no memory")), mock.patch(PRELOADS[1]) as search_load:
            startup.preload_if_serving().join(5)
        self.assertTrue(search_load.called)


class SavedEmbeddingsTests(SimpleTestCase):
    def setUp(self):
        retrieval._index.clear()
        self.addCleanup(retrieval._index.clear)
        self.path = Path(tempfile.mkdtemp()) / "guides.npz"

    def build(self):
        """Build the index with a stand-in embedder; returns how many texts were embedded."""
        embedder = WordEmbedder()
        retrieval._index.clear()
        with override_settings(AI_LOCAL_ENABLED=True, AI_EMBEDDINGS_FILE=str(self.path)), \
                mock.patch("trips.ai.retrieval._load_embedder", return_value=embedder), \
                mock.patch.object(embedder, "encode", wraps=embedder.encode) as encode:
            retrieval.preload()
        return sum(len(call.args[0]) for call in encode.call_args_list if len(call.args[0]) > 1)

    def test_second_start_reads_the_file_instead_of_embedding(self):
        self.assertGreater(self.build(), 10)            # first start embeds every guide chunk...
        self.assertTrue(self.path.exists())             # ...and saves them
        first = retrieval._index["matrix"].copy()
        self.assertEqual(self.build(), 0)               # second start embeds nothing
        np.testing.assert_array_equal(retrieval._index["matrix"], first)

    def test_changed_guides_or_model_invalidate_the_file(self):
        self.build()
        with override_settings(AI_EMBEDDING_MODEL="another/model"):   # a different model gives different vectors
            self.assertGreater(self.build(), 10)
