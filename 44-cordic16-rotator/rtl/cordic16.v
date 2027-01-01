`timescale 1ns/1ps
module cordic16(input clk, input reset, input in_valid, input [15:0] phase_in,
                output out_valid, output signed [15:0] sin_q15, output signed [15:0] cos_q15);
    localparam integer STAGES = 15;
    localparam signed [31:0] CORDIC_GAIN_INV_Q30 = 32'sd652032874;
    function signed [31:0] atan_constant;
        input integer index;
        begin
            case (index)
                0: atan_constant=32'sd536870912;  1: atan_constant=32'sd316933406;
                2: atan_constant=32'sd167458907;  3: atan_constant=32'sd85004756;
                4: atan_constant=32'sd42667331;   5: atan_constant=32'sd21354465;
                6: atan_constant=32'sd10679838;   7: atan_constant=32'sd5340245;
                8: atan_constant=32'sd2670163;    9: atan_constant=32'sd1335087;
                10: atan_constant=32'sd667544;    11: atan_constant=32'sd333772;
                12: atan_constant=32'sd166886;    13: atan_constant=32'sd83443;
                14: atan_constant=32'sd41722;     default: atan_constant=32'sd0;
            endcase
        end
    endfunction

    wire [1:0] quadrant = phase_in[15:14];
    wire [13:0] phase_offset = phase_in[13:0];
    wire signed [31:0] phase_bam = $signed({2'b00, phase_offset, 16'b0});
    wire signed [31:0] z_reduced = quadrant[0] ? (32'sh40000000 - phase_bam) : phase_bam;
    wire sin_negative = quadrant[1];
    wire cos_negative = quadrant[1] ^ quadrant[0];

    reg signed [31:0] x_init, y_init;
    reg signed [31:0] z_init;
    wire signed [31:0] x_pipe [0:STAGES];
    wire signed [31:0] y_pipe [0:STAGES];
    wire signed [31:0] z_pipe [0:STAGES];
    reg sin_sign_pipe [0:STAGES];
    reg cos_sign_pipe [0:STAGES];
    reg [STAGES:0] valid_pipe;
    assign x_pipe[0] = x_init;
    assign y_pipe[0] = y_init;
    assign z_pipe[0] = z_init;
    always @(posedge clk) begin
        if (reset) begin
            x_init <= 0; y_init <= 0; z_init <= 0;
            sin_sign_pipe[0] <= 0; cos_sign_pipe[0] <= 0; valid_pipe[0] <= 0;
        end else begin
            x_init <= CORDIC_GAIN_INV_Q30;
            y_init <= 0;
            z_init <= z_reduced;
            sin_sign_pipe[0] <= sin_negative;
            cos_sign_pipe[0] <= cos_negative;
            valid_pipe[0] <= in_valid;
        end
    end

    genvar g;
    generate for (g = 0; g < STAGES; g = g + 1) begin: stages
        cordic_stage #(.SHIFT(g), .ATAN_BAM(atan_constant(g))) stage_i(
            .clk(clk), .reset(reset), .x_in(x_pipe[g]), .y_in(y_pipe[g]), .z_in(z_pipe[g]),
            .x_out(x_pipe[g+1]), .y_out(y_pipe[g+1]), .z_out(z_pipe[g+1]));
        always @(posedge clk) begin
            if (reset) begin
                sin_sign_pipe[g+1] <= 0; cos_sign_pipe[g+1] <= 0; valid_pipe[g+1] <= 0;
            end else begin
                sin_sign_pipe[g+1] <= sin_sign_pipe[g];
                cos_sign_pipe[g+1] <= cos_sign_pipe[g];
                valid_pipe[g+1] <= valid_pipe[g];
            end
        end
    end endgenerate

    function signed [15:0] q30_to_q15;
        input signed [31:0] value;
        reg signed [31:0] shifted;
        begin
            shifted = (value + 32'sd16384) >>> 15;  // round to nearest
            if (shifted > 32767) q30_to_q15 = 16'sh7fff;
            else if (shifted < -32768) q30_to_q15 = 16'sh8000;
            else q30_to_q15 = shifted[15:0];
        end
    endfunction
    wire signed [31:0] signed_x = cos_sign_pipe[STAGES] ? -x_pipe[STAGES] : x_pipe[STAGES];
    wire signed [31:0] signed_y = sin_sign_pipe[STAGES] ? -y_pipe[STAGES] : y_pipe[STAGES];
    assign cos_q15 = q30_to_q15(signed_x);
    assign sin_q15 = q30_to_q15(signed_y);
    assign out_valid = valid_pipe[STAGES];
endmodule
