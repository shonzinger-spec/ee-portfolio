`timescale 1ns/1ps
// Random keys and blocks with gaps between them. Prints every result for
// tests/random_blocks.py, and checks that each appears 11 clock edges after
// its input was accepted.
module tb_random;
    localparam integer LATENCY = 11;
    reg clk = 0, reset = 1, in_valid = 0;
    reg [127:0] plaintext = 0, key = 0;
    wire out_valid;
    wire [127:0] ciphertext;
    aes128_pipeline dut(clk, reset, in_valid, plaintext, key, out_valid, ciphertext);
    always #5 clk = ~clk;

    reg [255:0] inputs [0:4095];
    reg [1023:0] file;
    integer count, sent, seed = 11;
    reg [LATENCY:1] expected_valid = 0;
    always @(posedge clk) expected_valid <= reset ? 0 : {expected_valid[LATENCY-1:1], in_valid};
    always @(negedge clk) if (!reset) begin
        if (out_valid !== expected_valid[LATENCY]) $fatal(1, "result at the wrong clock");
        if (out_valid) $display("RESULT %032x", ciphertext);
    end

    task send_all;
        begin
            sent = 0;
            while (sent < count) begin
                // Full speed first, then with random gaps. Idle clocks carry random data that must not matter.
                in_valid = (sent < count / 4) || (($random(seed) & 3) != 0);
                {key, plaintext} = in_valid ? inputs[sent] : {8{$random(seed)}};
                if (in_valid) sent = sent + 1;
                @(negedge clk);
            end
            in_valid = 0;
        end
    endtask

    initial begin
        if (!$value$plusargs("inputs=%s", file) || !$value$plusargs("count=%d", count)) $fatal(1, "missing arguments");
        $readmemh(file, inputs, 0, count - 1);
        repeat (3) @(negedge clk);
        reset = 0;
        send_all;
        repeat (LATENCY + 3) @(negedge clk);
        // Blocks under way are dropped by a reset.
        in_valid = 1; repeat (6) @(negedge clk);
        in_valid = 0; reset = 1; @(negedge clk); reset = 0;
        repeat (LATENCY + 3) @(negedge clk);
        $finish;
    end
endmodule
