`timescale 1ns/1ps

// Educational four-channel command fanout and return-path monitor.
// This module is a functional example, not safety-qualified control logic.

// One channel's copy of the command. The four copies are logically identical, so a
// synthesizer may merge them; these attributes ask Yosys and Vivado to keep them apart.
(* keep_hierarchy = "yes", DONT_TOUCH = "yes" *)
module rod_command_register #(
    parameter integer CMD_WIDTH = 8
) (
    input wire clk,
    input wire rst_n,
    input wire load,
    input wire [CMD_WIDTH-1:0] d,
    output reg [CMD_WIDTH-1:0] q
);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) q <= {CMD_WIDTH{1'b0}};
        else if (load) q <= d;
endmodule

module rod_control_guard #(
    parameter integer CMD_WIDTH = 8,
    parameter integer CURRENT_WIDTH = 8,
    // Half scale. Set this for the application; all ones disables overcurrent detection.
    parameter [CURRENT_WIDTH-1:0] CURRENT_LIMIT = {CURRENT_WIDTH{1'b1}} >> 1,
    // Clocks after a changed command (or reset) during which echoes are not judged.
    parameter integer ECHO_SETTLE = 4,
    // Each channel must return a judged, correct echo within this many clocks. Below 65536.
    parameter integer ECHO_TIMEOUT = 16
) (
    input wire clk,
    input wire rst_n,
    input wire command_valid,
    input wire [CMD_WIDTH-1:0] command_in,
    input wire [3:0] echo_valid,
    input wire [4*CMD_WIDTH-1:0] command_echo,
    input wire [4*CURRENT_WIDTH-1:0] driver_current,
    output reg [3:0] channel_enable,
    output reg [4*CMD_WIDTH-1:0] channel_command,
    output reg [3:0] mismatch_fault,
    output reg [3:0] short_fault,
    output reg [3:0] timeout_fault,
    output wire fault_interrupt
);

    wire [4*CMD_WIDTH-1:0] stored_command;
    reg [CMD_WIDTH-1:0] agreed_command;
    reg active_command_valid;
    reg [15:0] settle_count;
    reg [15:0] echo_age [0:3];
    integer comb_channel;
    integer seq_channel;
    integer vote_bit;

    genvar g;
    generate
        for (g = 0; g < 4; g = g + 1) begin : copy
            rod_command_register #(.CMD_WIDTH(CMD_WIDTH)) command (
                .clk(clk), .rst_n(rst_n), .load(command_valid), .d(command_in),
                .q(stored_command[g*CMD_WIDTH +: CMD_WIDTH]));
        end
    endgenerate

    // Three of four copies must hold a one. Any single wrong copy is outvoted.
    always @* begin
        for (vote_bit = 0; vote_bit < CMD_WIDTH; vote_bit = vote_bit + 1)
            agreed_command[vote_bit] =
                (stored_command[vote_bit] & stored_command[CMD_WIDTH + vote_bit]
                 & (stored_command[2*CMD_WIDTH + vote_bit] | stored_command[3*CMD_WIDTH + vote_bit]))
              | (stored_command[2*CMD_WIDTH + vote_bit] & stored_command[3*CMD_WIDTH + vote_bit]
                 & (stored_command[vote_bit] | stored_command[CMD_WIDTH + vote_bit]));
    end

    assign fault_interrupt = (|mismatch_fault) | (|short_fault) | (|timeout_fault);

    always @* begin
        channel_enable = 4'b0000;
        channel_command = {(4*CMD_WIDTH){1'b0}};
        for (comb_channel = 0; comb_channel < 4; comb_channel = comb_channel + 1) begin
            if (active_command_valid && !mismatch_fault[comb_channel]
                && !short_fault[comb_channel] && !timeout_fault[comb_channel]) begin
                channel_enable[comb_channel] = 1'b1;
                channel_command[comb_channel*CMD_WIDTH +: CMD_WIDTH] =
                    stored_command[comb_channel*CMD_WIDTH +: CMD_WIDTH];
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active_command_valid <= 1'b0;
            settle_count <= ECHO_SETTLE;
            mismatch_fault <= 4'b0000;
            short_fault <= 4'b0000;
            timeout_fault <= 4'b0000;
            for (seq_channel = 0; seq_channel < 4; seq_channel = seq_channel + 1)
                echo_age[seq_channel] <= 16'd0;
        end else begin
            if (command_valid)
                active_command_valid <= 1'b1;
            // Repeating the same command does not reopen the settling window.
            if (command_valid && command_in != agreed_command)
                settle_count <= ECHO_SETTLE;
            else if (settle_count != 16'd0)
                settle_count <= settle_count - 16'd1;

            for (seq_channel = 0; seq_channel < 4; seq_channel = seq_channel + 1) begin
                // Only a good echo restarts the age, so command changes cannot hide silence.
                if (active_command_valid) begin
                    if (echo_age[seq_channel] >= ECHO_TIMEOUT - 1)
                        timeout_fault[seq_channel] <= 1'b1;
                    else
                        echo_age[seq_channel] <= echo_age[seq_channel] + 16'd1;
                end
                if (stored_command[seq_channel*CMD_WIDTH +: CMD_WIDTH] != agreed_command)
                    mismatch_fault[seq_channel] <= 1'b1;
                // Before the first command the expected echo is zero (outputs off).
                // The pass conditions are tested so that an unknown value is a fault.
                if (echo_valid[seq_channel] && settle_count == 16'd0) begin
                    if (command_echo[seq_channel*CMD_WIDTH +: CMD_WIDTH] == agreed_command) begin
                        echo_age[seq_channel] <= 16'd0;
                        // A good echo on the last allowed clock is in time; a latched fault stays.
                        timeout_fault[seq_channel] <= timeout_fault[seq_channel];
                    end else begin
                        mismatch_fault[seq_channel] <= 1'b1;
                    end
                    // A returned asserted bit with its command bit low is
                    // an observable stuck-on/short indication in this model.
                    if ((command_echo[seq_channel*CMD_WIDTH +: CMD_WIDTH]
                         & ~agreed_command) != {CMD_WIDTH{1'b0}})
                        short_fault[seq_channel] <= 1'b1;
                end
                if (driver_current[seq_channel*CURRENT_WIDTH +: CURRENT_WIDTH] <= CURRENT_LIMIT) begin
                end else begin
                    short_fault[seq_channel] <= 1'b1;
                end
            end
        end
    end

endmodule
