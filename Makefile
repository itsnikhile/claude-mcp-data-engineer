.PHONY: install install-dev test demo gif

install:
	pip install -r requirements.txt

install-dev:
	pip install -r requirements-dev.txt

test:
	python -m pytest tests/ -v

demo:
	python scripts/demo.py

gif:
	python scripts/make_readme_gifs.py
