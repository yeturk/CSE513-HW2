CC = cc
CFLAGS = -std=c11 -O2 -Wall -Wextra

REQUIRED = traces/A-FIFO-3.csv traces/A-LRU-3.csv traces/A-OPT-3.csv traces/A-CLOCK-3.csv            traces/B-FIFO-3.csv traces/B-FIFO-4.csv
OWN = traces/C-FIFO-2.csv traces/D-FIFO-2.csv traces/D-LRU-2.csv traces/D-OPT-2.csv       traces/D-CLOCK-2.csv traces/D-rejected-FIFO-2.csv traces/D-rejected-LRU-2.csv       traces/E-FIFO-3.csv traces/E-OPT-3.csv

all: bin/replacement bin/first-touch bin/cow-observe

bin/replacement: src/replacement.c
	@mkdir -p bin
	$(CC) $(CFLAGS) $< -o $@

# The two observation programs are the unmodified supplied files.
bin/first-touch: supplied/first-touch.c
	@mkdir -p bin
	$(CC) $(CFLAGS) $< -o $@

bin/cow-observe: supplied/cow-observe.c
	@mkdir -p bin
	$(CC) $(CFLAGS) $< -o $@

# Regenerates every trace (CSV and table form) and the summary table.
traces: bin/replacement
	@sh scripts/run-required.sh
	@sh scripts/run-own-tests.sh
	@python3 scripts/summarize.py $(REQUIRED) $(OWN) > traces/summary.txt
	@echo "Traces written to traces/ (NAME.csv, NAME.txt and summary.txt)"

# Prints the summary table of the six required runs and the own tests.
summary: traces
	@echo
	@echo "Required runs (Section 3)"
	@python3 scripts/summarize.py $(REQUIRED)
	@echo
	@echo "Own tests and analysis examples (Section 4)"
	@python3 scripts/summarize.py $(OWN)

test: traces
	@sh tests/run-tests.sh

clean:
	rm -rf bin

.PHONY: all traces summary test clean
