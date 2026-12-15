`timescale 1ns/1ps

// Four-axis signed step-delta interpolator. All ports are synchronous to clk.
module stepper4_bresenham #(
    parameter STEP_W = 16,
    parameter STEP_HIGH_CYCLES = 2
) (
    input wire clk,
    input wire rst_n,
    input wire start,
    input wire signed [STEP_W-1:0] dx,
    input wire signed [STEP_W-1:0] dy,
    input wire signed [STEP_W-1:0] dz,
    input wire signed [STEP_W-1:0] da,
    input wire [31:0] tick_period_cycles,
    output wire ready,
    output reg busy,
    output reg done,
    output reg command_error,
    output reg master_tick,
    output reg step_x,
    output reg dir_x,
    output reg step_y,
    output reg dir_y,
    output reg step_z,
    output reg dir_z,
    output reg step_a,
    output reg dir_a
);
    function integer clog2;
        input integer value;
        integer work;
        begin
            work = value - 1;
            for (clog2 = 0; work > 0; clog2 = clog2 + 1)
                work = work >> 1;
            if (clog2 < 1) clog2 = 1;
        end
    endfunction
    localparam PULSE_COUNT_W = clog2(STEP_HIGH_CYCLES + 1);

    wire signed [STEP_W:0] dx_ext = {dx[STEP_W-1], dx};
    wire signed [STEP_W:0] dy_ext = {dy[STEP_W-1], dy};
    wire signed [STEP_W:0] dz_ext = {dz[STEP_W-1], dz};
    wire signed [STEP_W:0] da_ext = {da[STEP_W-1], da};
    wire [STEP_W:0] mag_x = dx_ext[STEP_W] ? -dx_ext : dx_ext;
    wire [STEP_W:0] mag_y = dy_ext[STEP_W] ? -dy_ext : dy_ext;
    wire [STEP_W:0] mag_z = dz_ext[STEP_W] ? -dz_ext : dz_ext;
    wire [STEP_W:0] mag_a = da_ext[STEP_W] ? -da_ext : da_ext;

    reg [STEP_W:0] major_len;
    reg [STEP_W:0] ticks_left;
    reg [STEP_W:0] mag_x_q, mag_y_q, mag_z_q, mag_a_q;
    reg [STEP_W:0] acc_x, acc_y, acc_z, acc_a;
    reg [31:0] tick_period_q;
    reg [31:0] tick_countdown;
    reg [PULSE_COUNT_W-1:0] pulse_left_x, pulse_left_y, pulse_left_z, pulse_left_a;
    reg [STEP_W:0] command_major;
    wire [STEP_W+1:0] sum_x = {1'b0, acc_x} + {1'b0, mag_x_q};
    wire [STEP_W+1:0] sum_y = {1'b0, acc_y} + {1'b0, mag_y_q};
    wire [STEP_W+1:0] sum_z = {1'b0, acc_z} + {1'b0, mag_z_q};
    wire [STEP_W+1:0] sum_a = {1'b0, acc_a} + {1'b0, mag_a_q};

    assign ready = ~busy;

    // Maximum signed magnitude is representable because magnitudes use STEP_W+1 bits.
    always @* begin
        command_major = mag_x;
        if (mag_y > command_major) command_major = mag_y;
        if (mag_z > command_major) command_major = mag_z;
        if (mag_a > command_major) command_major = mag_a;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            busy <= 1'b0; done <= 1'b0; command_error <= 1'b0; master_tick <= 1'b0;
            step_x <= 1'b0; step_y <= 1'b0; step_z <= 1'b0; step_a <= 1'b0;
            dir_x <= 1'b0; dir_y <= 1'b0; dir_z <= 1'b0; dir_a <= 1'b0;
            major_len <= 0; ticks_left <= 0;
            mag_x_q <= 0; mag_y_q <= 0; mag_z_q <= 0; mag_a_q <= 0;
            acc_x <= 0; acc_y <= 0; acc_z <= 0; acc_a <= 0;
            tick_period_q <= 0; tick_countdown <= 0;
            pulse_left_x <= 0; pulse_left_y <= 0; pulse_left_z <= 0; pulse_left_a <= 0;
        end else begin
            done <= 1'b0;
            command_error <= 1'b0;
            master_tick <= 1'b0;

            // Each step output is a registered pulse with exactly the parameterized width.
            if (step_x) begin
                if (pulse_left_x <= 1) begin step_x <= 1'b0; pulse_left_x <= 0; end
                else pulse_left_x <= pulse_left_x - 1'b1;
            end
            if (step_y) begin
                if (pulse_left_y <= 1) begin step_y <= 1'b0; pulse_left_y <= 0; end
                else pulse_left_y <= pulse_left_y - 1'b1;
            end
            if (step_z) begin
                if (pulse_left_z <= 1) begin step_z <= 1'b0; pulse_left_z <= 0; end
                else pulse_left_z <= pulse_left_z - 1'b1;
            end
            if (step_a) begin
                if (pulse_left_a <= 1) begin step_a <= 1'b0; pulse_left_a <= 0; end
                else pulse_left_a <= pulse_left_a - 1'b1;
            end

            if (start && !busy) begin
                if (tick_period_cycles < STEP_HIGH_CYCLES + 1) begin
                    command_error <= 1'b1;
                end else if (command_major == 0) begin
                    done <= 1'b1;
                end else begin
                    dir_x <= dx_ext[STEP_W]; dir_y <= dy_ext[STEP_W];
                    dir_z <= dz_ext[STEP_W]; dir_a <= da_ext[STEP_W];
                    mag_x_q <= mag_x; mag_y_q <= mag_y; mag_z_q <= mag_z; mag_a_q <= mag_a;
                    major_len <= command_major; ticks_left <= command_major;
                    acc_x <= 0; acc_y <= 0; acc_z <= 0; acc_a <= 0;
                    tick_period_q <= tick_period_cycles;
                    tick_countdown <= tick_period_cycles - 1'b1;
                    busy <= 1'b1;
                end
            end else if (busy) begin
                if (ticks_left == 0) begin
                    // Keep busy/ready low until every final step pulse has returned low.
                    if (!(step_x || step_y || step_z || step_a)) begin
                        busy <= 1'b0;
                        done <= 1'b1;
                    end
                end else if (tick_countdown != 0) begin
                    tick_countdown <= tick_countdown - 1'b1;
                end else begin
                    master_tick <= 1'b1;
                    tick_countdown <= tick_period_q - 1'b1;
                    ticks_left <= ticks_left - 1'b1;

                    if (sum_x >= {1'b0, major_len}) begin
                        acc_x <= sum_x - {1'b0, major_len};
                        step_x <= 1'b1; pulse_left_x <= STEP_HIGH_CYCLES;
                    end else acc_x <= sum_x[STEP_W:0];
                    if (sum_y >= {1'b0, major_len}) begin
                        acc_y <= sum_y - {1'b0, major_len};
                        step_y <= 1'b1; pulse_left_y <= STEP_HIGH_CYCLES;
                    end else acc_y <= sum_y[STEP_W:0];
                    if (sum_z >= {1'b0, major_len}) begin
                        acc_z <= sum_z - {1'b0, major_len};
                        step_z <= 1'b1; pulse_left_z <= STEP_HIGH_CYCLES;
                    end else acc_z <= sum_z[STEP_W:0];
                    if (sum_a >= {1'b0, major_len}) begin
                        acc_a <= sum_a - {1'b0, major_len};
                        step_a <= 1'b1; pulse_left_a <= STEP_HIGH_CYCLES;
                    end else acc_a <= sum_a[STEP_W:0];
                end
            end
        end
    end
endmodule
