CC = cc
CFLAGS = -std=c11 -O2 -Wall -Wextra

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

traces: bin/replacement
	sh scripts/run-required.sh
	sh scripts/run-own-tests.sh

test: traces
	sh tests/run-tests.sh
	python3 tests/fuzz_invariants.py

clean:
	rm -rf bin

.PHONY: all traces test clean
