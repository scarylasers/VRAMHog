from gpu_monitor.process_labeler import match_label


def test_comfyui_from_cmdline():
    assert match_label("python.exe", "python main.py --comfyui-path C:/ComfyUI") == "ComfyUI"


def test_animatediff():
    assert match_label("python.exe", "run animatediff pipeline") == "AnimateDiff"


def test_ollama_by_name():
    assert match_label("ollama.exe", "") == "Ollama"


def test_first_match_wins():
    # comfyui appears before chrome in the keyword map
    assert match_label("python.exe", "comfyui launched from chrome") == "ComfyUI"


def test_no_match_returns_none():
    assert match_label("randomtool.exe", "some args") is None


def test_case_insensitive():
    assert match_label("Python.EXE", "OLLAMA serve") == "Ollama"
