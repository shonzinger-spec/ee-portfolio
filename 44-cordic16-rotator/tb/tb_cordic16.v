`timescale 1ns/1ps
module tb_cordic16;
    reg clk = 0, reset = 1, in_valid = 0;
    reg [15:0] phase_in = 0;
    wire out_valid;
    wire signed [15:0] sin_q15, cos_q15;
    reg [15:0] phases [0:267];
    integer sent, received, error_s, error_c, abs_err, max_error;
    real angle_rad, expected_s, expected_c;
    cordic16 dut(clk, reset, in_valid, phase_in, out_valid, sin_q15, cos_q15);
    always #5 clk = ~clk;

    always @(posedge clk) begin
        if (reset) received = 0;
        else if (out_valid) begin
            angle_rad = 6.283185307179586 * phases[received] / 65536.0;
            expected_s = $sin(angle_rad) * 32768.0;
            expected_c = $cos(angle_rad) * 32768.0;
            error_s = $rtoi(expected_s + 32768.5) - 32768 - $signed(sin_q15);
            error_c = $rtoi(expected_c + 32768.5) - 32768 - $signed(cos_q15);
            if (error_s < -3 || error_s > 3)
                $fatal(1, "sine error > 3 LSB at phase %0d: got %0d expected %0d", phases[received], sin_q15, $rtoi(expected_s));
            if (error_c < -3 || error_c > 3)
                $fatal(1, "cosine error > 3 LSB at phase %0d: got %0d expected %0d", phases[received], cos_q15, $rtoi(expected_c));
            abs_err = (error_s < 0) ? -error_s : error_s;
            if (abs_err > max_error) max_error = abs_err;
            abs_err = (error_c < 0) ? -error_c : error_c;
            if (abs_err > max_error) max_error = abs_err;
            received = received + 1;
        end
    end

    initial begin
        phases[0]=16'd0;     phases[1]=16'd2731;  phases[2]=16'd5461;
        phases[3]=16'd8192;  phases[4]=16'd10923; phases[5]=16'd16384;
        phases[6]=16'd21845; phases[7]=16'd32768; phases[8]=16'd38229;
        phases[9]=16'd49152; phases[10]=16'd57344; phases[11]=16'd65354;
        for (sent = 12; sent < 268; sent = sent + 1)
            phases[sent] = (sent - 12) * 257;
        max_error = 0;
        repeat (3) @(posedge clk);
        @(negedge clk); reset = 0; in_valid = 1;
        for (sent = 0; sent < 268; sent = sent + 1) begin
            phase_in = phases[sent];
            @(negedge clk);
        end
        in_valid = 0;
        wait (received == 268);
        $display("PASS: 268 phases incl. full-turn sweep, max sine/cosine error %0d LSB", max_error);
        $finish;
    end
    initial begin #5000; $fatal(1, "timeout waiting for CORDIC results"); end
endmodule
