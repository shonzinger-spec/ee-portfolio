`timescale 1ns/1ps
// Every one of the 65536 phases, with gaps between inputs, exact latency, and
// a reset in the middle.
module tb_full_turn;
    localparam integer LATENCY = 16;  // clock edges from accepting a phase to its result
    reg clk = 0, reset = 1, in_valid = 0;
    reg [15:0] phase_in = 0;
    wire out_valid;
    wire signed [15:0] sin_q15, cos_q15;
    cordic16 dut(clk, reset, in_valid, phase_in, out_valid, sin_q15, cos_q15);
    always #5 clk = ~clk;

    reg [LATENCY:1] valid_delay = 0;
    reg [15:0] phase_delay [1:LATENCY];
    integer i, sent = 0, received = 0, seed = 3;
    real angle, want_s, want_c, error_s, error_c, worst = 0.0, sum = 0.0;
    function real limited(input real value);
        limited = (value > 32767.0) ? 32767.0 : value;
    endfunction
    function real size(input real value);
        size = (value < 0.0) ? -value : value;
    endfunction

    always @(posedge clk) begin
        valid_delay <= reset ? 0 : {valid_delay[LATENCY-1:1], in_valid};
        phase_delay[1] <= phase_in;
        for (i = 2; i <= LATENCY; i = i + 1) phase_delay[i] <= phase_delay[i-1];
    end
    always @(negedge clk) begin
        if (out_valid !== valid_delay[LATENCY] && !reset) $fatal(1, "result at the wrong clock");
        if (out_valid === 1'b1) begin
            angle = 6.283185307179586 * phase_delay[LATENCY] / 65536.0;
            want_s = limited($sin(angle) * 32768.0); want_c = limited($cos(angle) * 32768.0);
            error_s = sin_q15 - want_s; error_c = cos_q15 - want_c;
            if (size(error_s) > 2.6 || size(error_c) > 2.6)
                $fatal(1, "phase %0d: sine off by %0.2f, cosine off by %0.2f", phase_delay[LATENCY], error_s, error_c);
            if (size(error_s) > worst) worst = size(error_s);
            if (size(error_c) > worst) worst = size(error_c);
            sum = sum + error_s + error_c;
            received = received + 1;
        end
    end

    initial begin
        repeat (3) @(negedge clk);
        reset = 0;
        while (sent < 65536) begin
            in_valid = (sent < 2000) || (($random(seed) & 7) != 0);
            // An unused phase on idle clocks must not matter.
            phase_in = in_valid ? sent : $random(seed);
            if (in_valid) sent = sent + 1;
            @(negedge clk);
        end
        in_valid = 0;
        repeat (LATENCY + 4) @(negedge clk);
        if (received != 65536) $fatal(1, "%0d results for 65536 phases", received);
        if (size(sum / 131072.0) > 0.05) $fatal(1, "results lean by %0.3f LSB", sum / 131072.0);
        // Work in progress is dropped by a reset.
        in_valid = 1; repeat (5) @(negedge clk);
        in_valid = 0; reset = 1; @(negedge clk); reset = 0;
        repeat (LATENCY + 4) begin
            @(negedge clk);
            if (out_valid !== 1'b0) $fatal(1, "a result survived reset");
        end
        $display("PASS: all 65536 phases, latency %0d clocks, largest error %0.2f LSB, mean error %0.3f LSB",
                 LATENCY, worst, sum / 131072.0);
        $finish;
    end
endmodule
