.PHONY: all data run test clean

all: data run test

data:
	python3 tools/generate_dataset.py

run:
	python3 run_pipeline.py

test:
	python3 -m unittest discover -s tests -v

clean:
	rm -rf output/*.csv output/*.html output/*.md __pycache__ factorypulse/__pycache__ tests/__pycache__
