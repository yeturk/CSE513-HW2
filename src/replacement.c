/* CSE513 Assignment 2: page-replacement simulator with read/write state.
 *
 * Based on the supplied replacement.c from the CSE513 Week 6 reading
 * (Mehmet Gokturk), kept unmodified in supplied/replacement.c.
 *
 * Reused from the supplied file: the four victim rules (FIFO by load time,
 * LRU by last use, OPT by farthest next use with lowest-index ties, Clock
 * with a hand that clears reference bits while scanning) and the idea of one
 * CSV row per reference.
 *
 * Added for the assignment: page:operation input with validation, a dirty
 * bit per frame, eviction and dirty-writeback accounting, the cost model,
 * dirty bits in every trace row, a summary block and internal state checks.
 *
 * This is a deterministic teaching model, not a model of the Linux kernel.
 *
 * Usage: replacement [--csv] FIFO|LRU|OPT|CLOCK frames page:op [page:op ...]
 * Example: replacement LRU 3 7:R 0:W 1:R 2:W
 *
 * The default output is an aligned table for reading. With --csv the same
 * information is printed as one CSV row per reference followed by two summary
 * lines starting with '#'; the traces in traces/ and the tests use that form.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_FRAMES 64
#define MAX_REFS 256
#define MAX_PAGE 999

/* Fixed teaching costs from Section 3, in microseconds. */
#define COST_ACCESS_US 1L
#define COST_INPUT_US 10000L
#define COST_OUTPUT_US 10000L

#define EXIT_BAD_INPUT 2
#define EXIT_INTERNAL 3

enum policy { FIFO, LRU, OPT, CLOCK, POLICY_COUNT };
static const char *const POLICY_NAMES[POLICY_COUNT] = {"FIFO", "LRU", "OPT", "CLOCK"};

struct reference {
    int page;
    char op; /* 'R' or 'W' */
};

struct frame {
    int page;      /* -1 while the frame is empty */
    int dirty;     /* 1 after a write since the page was loaded */
    int refbit;    /* Clock reference bit */
    int loaded_at; /* step index of the load, for FIFO */
    int last_used; /* step index of the latest access, for LRU */
};

static void reject(const char *reason, const char *value) {
    fprintf(stderr, "Invalid input: %s", reason);
    if (value)
        fprintf(stderr, " (got \"%s\")", value);
    fputc('\n', stderr);
    exit(EXIT_BAD_INPUT);
}

/* Parses a string of decimal digits only. Returns -1 if it is empty, too
 * long or contains any other character (sign, space, letter). */
static int parse_digits(const char *s, size_t length) {
    if (length == 0 || length > 4)
        return -1;
    int value = 0;
    for (size_t i = 0; i < length; i++) {
        if (s[i] < '0' || s[i] > '9')
            return -1;
        value = value * 10 + (s[i] - '0');
    }
    return value;
}

static struct reference parse_reference(const char *token) {
    const char *colon = strchr(token, ':');
    if (!colon)
        reject("each reference must look like page:operation, for example 7:R", token);
    int page = parse_digits(token, (size_t)(colon - token));
    if (page < 0 || page > MAX_PAGE)
        reject("page number must be an integer from 0 to 999", token);
    if ((colon[1] != 'R' && colon[1] != 'W') || colon[2] != '\0')
        reject("operation must be exactly R or W", token);
    struct reference r = {page, colon[1]};
    return r;
}

static int find_page(const struct frame *frames, int capacity, int page) {
    for (int i = 0; i < capacity; i++)
        if (frames[i].page == page)
            return i;
    return -1;
}

/* Step index of the next reference to this page after step t, or n if the
 * page is never referenced again. The operation (R or W) is ignored. */
static int next_use(const struct reference *refs, int n, int t, int page) {
    for (int j = t + 1; j < n; j++)
        if (refs[j].page == page)
            return j;
    return n;
}

/* FIFO, LRU and OPT: the lowest-index empty frame if there is one,
 * otherwise the frame chosen by the policy's victim rule. */
static int select_frame(enum policy policy, const struct frame *frames, int capacity,
                        const struct reference *refs, int n, int t) {
    for (int i = 0; i < capacity; i++)
        if (frames[i].page < 0)
            return i;

    int chosen = 0;
    if (policy == FIFO) {
        for (int i = 1; i < capacity; i++)
            if (frames[i].loaded_at < frames[chosen].loaded_at)
                chosen = i;
    } else if (policy == LRU) {
        for (int i = 1; i < capacity; i++)
            if (frames[i].last_used < frames[chosen].last_used)
                chosen = i;
    } else { /* OPT: strictly farther wins, so ties keep the lowest index */
        int farthest = next_use(refs, n, t, frames[0].page);
        for (int i = 1; i < capacity; i++) {
            int distance = next_use(refs, n, t, frames[i].page);
            if (distance > farthest) {
                farthest = distance;
                chosen = i;
            }
        }
    }
    return chosen;
}

/* Clock: starting at the hand, clear reference bits that are 1 and advance
 * until an empty frame or a frame with reference bit 0 is found. */
static int clock_select(struct frame *frames, int capacity, int hand) {
    while (frames[hand].page >= 0 && frames[hand].refbit) {
        frames[hand].refbit = 0;
        hand = (hand + 1) % capacity;
    }
    return hand;
}

/* ---- CSV output ------------------------------------------------------- */

static void print_frames(const struct frame *frames, int capacity) {
    putchar('"');
    for (int i = 0; i < capacity; i++) {
        if (i)
            putchar(' ');
        if (frames[i].page < 0)
            putchar('-');
        else
            printf("%d", frames[i].page);
    }
    putchar('"');
}

static void print_dirty_bits(const struct frame *frames, int capacity) {
    putchar('"');
    for (int i = 0; i < capacity; i++) {
        if (i)
            putchar(' ');
        if (frames[i].page < 0)
            putchar('-');
        else
            putchar(frames[i].dirty ? '1' : '0');
    }
    putchar('"');
}

static void print_reference_bits(const struct frame *frames, int capacity) {
    putchar('"');
    for (int i = 0; i < capacity; i++) {
        if (i)
            putchar(' ');
        putchar(frames[i].refbit ? '1' : '0');
    }
    putchar('"');
}

/* ---- Table output ----------------------------------------------------- */

/* Each frame cell is four characters wide: the page number and '*' if dirty. */
static int frames_width(int capacity) {
    int width = capacity * 5 - 1;
    return width < 6 ? 6 : width;
}

static int bits_width(int capacity) {
    int width = capacity * 2 - 1;
    return width < 6 ? 6 : width;
}

static void print_table_header(int policy, int capacity, int n) {
    printf("Policy: %s   Frames: %d   References: %d\n", POLICY_NAMES[policy], capacity, n);
    puts("A * after a page number marks a dirty page; - is an empty frame.");
    if (policy == CLOCK)
        puts("R bits are the reference bits by frame; Hand is the next frame the hand examines.");
    putchar('\n');
    printf("Step  Ref    Result  Victim  Writeback  ");
    if (policy == CLOCK)
        printf("%-*s  %-*s  Hand\n", frames_width(capacity), "Frames", bits_width(capacity), "R bits");
    else
        puts("Frames");
}

static void print_table_row(int policy, const struct frame *frames, int capacity, int step,
                            struct reference ref, int fault, int victim, int writeback, int hand) {
    printf("%4d  %3d:%c  %-6s  ", step, ref.page, ref.op, fault ? "FAULT" : "HIT");
    if (victim < 0)
        printf("%-6s", "-");
    else
        printf("%-6d", victim);
    printf("  %-9s ", writeback ? "yes" : "no");

    int printed = 0;
    for (int i = 0; i < capacity; i++) {
        if (frames[i].page < 0)
            printed += printf("   - ");
        else
            printed += printf(" %3d%c", frames[i].page, frames[i].dirty ? '*' : ' ');
    }
    if (policy == CLOCK) {
        printf("%*s ", frames_width(capacity) + 1 - printed, "");
        printed = 0;
        for (int i = 0; i < capacity; i++)
            printed += printf(" %d", frames[i].refbit);
        printf("%*s  %4d", bits_width(capacity) + 1 - printed, "", hand);
    }
    putchar('\n');
}

static void print_table_summary(int n, long hits, long faults, long evictions, long writebacks,
                                int final_dirty, long total_us) {
    puts("\nSummary");
    printf("  References            %6d\n", n);
    printf("  Hits                  %6ld\n", hits);
    printf("  Faults                %6ld\n", faults);
    printf("  Evictions             %6ld\n", evictions);
    printf("  Dirty writebacks      %6ld\n", writebacks);
    printf("  Dirty pages resident  %6d   (left in memory at the end, not flushed)\n", final_dirty);
    printf("\nCost model: m = %ld us per reference, Tin = %ld us per page input, "
           "Tout = %ld us per dirty writeback\n",
           COST_ACCESS_US, COST_INPUT_US, COST_OUTPUT_US);
    printf("  Total   = %d x %ld + %ld x %ld + %ld x %ld = %ld us\n", n, COST_ACCESS_US, faults,
           COST_INPUT_US, writebacks, COST_OUTPUT_US, total_us);
    printf("  Average = %ld / %d = %.3f us per reference\n", total_us, n, (double)total_us / n);
}

/* ---- Checks and main ---------------------------------------------------- */

static void internal_error(const char *what, int step) {
    fprintf(stderr, "Internal check failed at step %d: %s\n", step, what);
    exit(EXIT_INTERNAL);
}

/* A page may occupy at most one frame. Capacity cannot be exceeded because
 * the frame array has exactly `capacity` usable entries. */
static void check_no_duplicates(const struct frame *frames, int capacity, int step) {
    for (int i = 0; i < capacity; i++)
        for (int j = i + 1; j < capacity; j++)
            if (frames[i].page >= 0 && frames[i].page == frames[j].page)
                internal_error("a page is resident in two frames", step);
}

int main(int argc, char **argv) {
    const char *program = argv[0];
    int csv = 0;
    if (argc > 1 && !strcmp(argv[1], "--csv")) {
        csv = 1;
        argv++; /* the remaining arguments keep their usual positions */
        argc--;
    } else if (argc > 1 && argv[1][0] == '-' && argv[1][1] == '-') {
        reject("the only option is --csv", argv[1]);
    }
    if (argc < 3) {
        fprintf(stderr,
                "Usage: %s [--csv] FIFO|LRU|OPT|CLOCK frames page:op [page:op ...]\n"
                "  frames: 1 to %d\n"
                "  page:op: page 0 to %d, operation R or W, at most %d references\n"
                "  --csv: print one CSV row per reference instead of a table\n"
                "Example: %s LRU 3 7:R 0:W 1:R 2:W\n",
                program, MAX_FRAMES, MAX_PAGE, MAX_REFS, program);
        return EXIT_BAD_INPUT;
    }

    int policy = -1;
    for (int i = 0; i < POLICY_COUNT; i++)
        if (!strcmp(argv[1], POLICY_NAMES[i]))
            policy = i;
    if (policy < 0)
        reject("policy must be FIFO, LRU, OPT or CLOCK", argv[1]);

    int capacity = parse_digits(argv[2], strlen(argv[2]));
    if (capacity < 1 || capacity > MAX_FRAMES)
        reject("frame count must be an integer from 1 to 64", argv[2]);

    int n = argc - 3;
    if (n == 0)
        reject("the reference sequence must not be empty", NULL);
    if (n > MAX_REFS)
        reject("at most 256 references are accepted", NULL);

    struct reference refs[MAX_REFS];
    for (int i = 0; i < n; i++)
        refs[i] = parse_reference(argv[i + 3]);

    struct frame frames[MAX_FRAMES];
    for (int i = 0; i < capacity; i++) {
        struct frame empty = {-1, 0, 0, 0, 0};
        frames[i] = empty;
    }

    int hand = 0;
    long hits = 0, faults = 0, evictions = 0, writebacks = 0;

    if (csv)
        puts("step,page,op,result,victim,dirty_writeback,frames,dirty_bits,reference_bits,next_hand");
    else
        print_table_header(policy, capacity, n);

    for (int t = 0; t < n; t++) {
        int slot = find_page(frames, capacity, refs[t].page);
        int fault = slot < 0;
        int victim = -1;
        int writeback = 0;

        if (fault) {
            faults++;
            slot = policy == CLOCK ? clock_select(frames, capacity, hand)
                                   : select_frame((enum policy)policy, frames, capacity, refs, n, t);
            if (frames[slot].page >= 0) { /* an initial fill is not an eviction */
                victim = frames[slot].page;
                evictions++;
                if (frames[slot].dirty) {
                    writeback = 1;
                    writebacks++;
                }
            }
            frames[slot].page = refs[t].page;
            frames[slot].dirty = 0; /* a loaded or reloaded page starts clean */
            frames[slot].loaded_at = t;
            if (policy == CLOCK)
                hand = (slot + 1) % capacity; /* a hit never moves the hand */
        } else {
            hits++;
        }

        /* Apply the operation: W sets the dirty bit, R leaves it unchanged. */
        if (refs[t].op == 'W')
            frames[slot].dirty = 1;
        frames[slot].last_used = t;
        frames[slot].refbit = 1;

        check_no_duplicates(frames, capacity, t + 1);

        if (!csv) {
            print_table_row(policy, frames, capacity, t + 1, refs[t], fault, victim, writeback, hand);
            continue;
        }
        printf("%d,%d,%c,%s,", t + 1, refs[t].page, refs[t].op, fault ? "FAULT" : "HIT");
        if (victim < 0)
            putchar('-');
        else
            printf("%d", victim);
        printf(",%s,", writeback ? "yes" : "no");
        print_frames(frames, capacity);
        putchar(',');
        print_dirty_bits(frames, capacity);
        if (policy == CLOCK) {
            putchar(',');
            print_reference_bits(frames, capacity);
            printf(",%d\n", hand);
        } else {
            puts(",-,-");
        }
    }

    if (hits + faults != n)
        internal_error("hits + faults differs from the number of references", n);
    if (writebacks > evictions || evictions > faults)
        internal_error("expected dirty writebacks <= evictions <= faults", n);

    int final_dirty = 0;
    for (int i = 0; i < capacity; i++)
        if (frames[i].page >= 0 && frames[i].dirty)
            final_dirty++;

    /* Total modeled time = N*m + F*Tin + D*Tout. Pages still dirty at the
     * end are reported but not flushed, so they add no cost. */
    long total_us = n * COST_ACCESS_US + faults * COST_INPUT_US + writebacks * COST_OUTPUT_US;

    if (!csv) {
        print_table_summary(n, hits, faults, evictions, writebacks, final_dirty, total_us);
        return 0;
    }
    printf("# policy=%s frames=%d references=%d hits=%ld faults=%ld evictions=%ld "
           "dirty_writebacks=%ld final_resident_dirty=%d\n",
           POLICY_NAMES[policy], capacity, n, hits, faults, evictions, writebacks, final_dirty);
    printf("# access_us=%ld input_us=%ld output_us=%ld total_us=%ld average_us=%.3f\n",
           COST_ACCESS_US, COST_INPUT_US, COST_OUTPUT_US, total_us, (double)total_us / n);
    return 0;
}
