// Reference check for the unsigned cursor in docs/compiler/loop-expansion.md.
#include <cstdint>
#include <cstdlib>
#include <iostream>

using Byte = std::uint8_t;
enum class Status { valid, invalid_step, mismatch };

Status check(Byte lo, Byte hi, Byte step, bool closed) {
    if (step == 0) return Status::invalid_step;

    // The independent reference uses a wider, exclusive stop in [0, 256].
    const unsigned stop = unsigned(hi) + unsigned(closed);
    unsigned expected = lo;

    // The candidate keeps its cursor and remaining distance in one byte each.
    if (lo < hi || (closed && lo == hi)) {
        Byte i = lo;
        for (;;) {
            if (expected >= stop || i != expected) return Status::mismatch;
            expected += step;

            const Byte gap = Byte(hi - i);
            if (closed ? gap < step : gap <= step) break;

            // Catch a bad advancement even if the byte conversion would wrap.
            if (unsigned(i) + step > 255u) return Status::mismatch;
            i = Byte(i + step);
        }
    }
    return expected >= stop ? Status::valid : Status::mismatch;
}

int main() {
    unsigned long valid_cases = 0, rejected = 0;
    for (bool closed : {false, true}) {
        for (unsigned lo = 0; lo < 256; ++lo) {
            for (unsigned hi = 0; hi < 256; ++hi) {
                for (unsigned step = 0; step < 256; ++step) {
                    const auto result = check(Byte(lo), Byte(hi), Byte(step), closed);
                    if (result != (step == 0 ? Status::invalid_step : Status::valid)) {
                        std::cerr << "lo=" << lo << " hi=" << hi << " step=" << step
                                  << " closed=" << closed << '\n';
                        return EXIT_FAILURE;
                    }
                    if (result == Status::valid) ++valid_cases;
                    else ++rejected;
                }
            }
        }
    }
    std::cout << valid_cases << " valid, " << rejected << " zero-step rejections\n";
    return valid_cases == 33423360UL && rejected == 131072UL ? EXIT_SUCCESS : EXIT_FAILURE;
}
