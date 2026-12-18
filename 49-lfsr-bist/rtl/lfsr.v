// lfsr.v - parameterized Fibonacci LFSR for BIST / PRNG.
// Primitive feedback polynomials (maximal length 2^W-1):
//   WIDTH 16: x^16 + x^14 + x^13 + x^11 + 1
//   WIDTH 32: x^32 + x^22 + x^2  + x    + 1
//   WIDTH 64: x^64 + x^63 + x^61 + x^60 + 1
// Shift-left Fibonacci: new LSB = XOR of tap bits (tap p -> index p-1),
// output bit = MSB.  Synthesizable (case on elaboration-time parameter).
`timescale 1ns/1ps
module lfsr #(parameter WIDTH = 16) (
    input  wire             clk,
    input  wire             rst,      // sync reset to all-ones (nonzero)
    input  wire             load,     // load seed
    input  wire [WIDTH-1:0] seed,
    output wire [WIDTH-1:0] state,
    output wire             bit_out
);
    reg [WIDTH-1:0] r;
    assign state   = r;
    assign bit_out = r[WIDTH-1];

    function automatic fb;
        input [63:0] s;
        begin
            case (WIDTH)
                16:      fb = s[15] ^ s[13] ^ s[12] ^ s[10];
                32:      fb = s[31] ^ s[21] ^ s[1]  ^ s[0];
                64:      fb = s[63] ^ s[62] ^ s[60] ^ s[59];
                default: fb = s[0];
            endcase
        end
    endfunction

    always @(posedge clk) begin
        if (rst)       r <= {WIDTH{1'b1}};
        else if (load) r <= seed;
        else           r <= {r[WIDTH-2:0], fb(r)};
    end
endmodule
