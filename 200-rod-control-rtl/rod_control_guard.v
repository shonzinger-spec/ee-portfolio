`timescale 1ns/1ps

// Educational four-channel command fanout and return-path monitor.
// This module is a functional example, not safety-qualified control logic.
module rod_control_guard #(
    parameter integer CMD_WIDTH = 8,
    parameter integer CURRENT_WIDTH = 8,
    parameter [CURRENT_WIDTH-1:0] CURRENT_LIMIT = {CURRENT_WIDTH{1'b1}}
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
    output wire fault_interrupt
);

    reg [CMD_WIDTH-1:0] active_command;
    reg active_command_valid;
    integer comb_channel;
    integer seq_channel;

    assign fault_interrupt = (|mismatch_fault) | (|short_fault);

    always @* begin
        channel_enable = 4'b0000;
        channel_command = {(4*CMD_WIDTH){1'b0}};
        for (comb_channel = 0; comb_channel < 4; comb_channel = comb_channel + 1) begin
            if (active_command_valid && !mismatch_fault[comb_channel] && !short_fault[comb_channel]) begin
                channel_enable[comb_channel] = 1'b1;
                channel_command[comb_channel*CMD_WIDTH +: CMD_WIDTH] = active_command;
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active_command <= {CMD_WIDTH{1'b0}};
            active_command_valid <= 1'b0;
            mismatch_fault <= 4'b0000;
            short_fault <= 4'b0000;
        end else begin
            if (command_valid) begin
                active_command <= command_in;
                active_command_valid <= 1'b1;
            end
            for (seq_channel = 0; seq_channel < 4; seq_channel = seq_channel + 1) begin
                if (echo_valid[seq_channel] && active_command_valid) begin
                    if (command_echo[seq_channel*CMD_WIDTH +: CMD_WIDTH] != active_command) begin
                        mismatch_fault[seq_channel] <= 1'b1;
                    end
                    if ((command_echo[seq_channel*CMD_WIDTH +: CMD_WIDTH]
                         & ~active_command) != {CMD_WIDTH{1'b0}}) begin
                        // A returned asserted bit with its command bit low is
                        // an observable stuck-on/short indication in this model.
                        short_fault[seq_channel] <= 1'b1;
                    end
                end
                if (driver_current[seq_channel*CURRENT_WIDTH +: CURRENT_WIDTH] > CURRENT_LIMIT) begin
                    short_fault[seq_channel] <= 1'b1;
                end
            end
        end
    end

endmodule
