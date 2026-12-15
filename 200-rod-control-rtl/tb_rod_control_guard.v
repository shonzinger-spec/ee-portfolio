`timescale 1ns/1ps

module tb_rod_control_guard;
    localparam integer CMD_WIDTH = 8;
    localparam integer CURRENT_WIDTH = 8;
    localparam [CURRENT_WIDTH-1:0] CURRENT_LIMIT = 8'd100;
    reg clk = 1'b0;
    reg rst_n = 1'b0;
    reg command_valid = 1'b0;
    reg [CMD_WIDTH-1:0] command_in = {CMD_WIDTH{1'b0}};
    reg [3:0] echo_valid = 4'b0000;
    reg [4*CMD_WIDTH-1:0] command_echo = {(4*CMD_WIDTH){1'b0}};
    reg [4*CURRENT_WIDTH-1:0] driver_current = {(4*CURRENT_WIDTH){1'b0}};
    wire [3:0] channel_enable;
    wire [4*CMD_WIDTH-1:0] channel_command;
    wire [3:0] mismatch_fault;
    wire [3:0] short_fault;
    wire fault_interrupt;
    integer checks = 0;

    always #5 clk = ~clk;

    rod_control_guard #(
        .CMD_WIDTH(CMD_WIDTH),
        .CURRENT_WIDTH(CURRENT_WIDTH),
        .CURRENT_LIMIT(CURRENT_LIMIT)
    ) dut (
        .clk(clk),
        .rst_n(rst_n),
        .command_valid(command_valid),
        .command_in(command_in),
        .echo_valid(echo_valid),
        .command_echo(command_echo),
        .driver_current(driver_current),
        .channel_enable(channel_enable),
        .channel_command(channel_command),
        .mismatch_fault(mismatch_fault),
        .short_fault(short_fault),
        .fault_interrupt(fault_interrupt)
    );

    task automatic check;
        input condition;
        input [8*120-1:0] message;
        begin
            checks = checks + 1;
            if (condition !== 1'b1) begin
                $display("FAIL: %0s at t=%0t", message, $time);
                $fatal(1);
            end
        end
    endtask

    task automatic tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    initial begin
        tick();
        rst_n = 1'b1;
        tick();
        check(channel_enable == 4'b0000, "reset leaves all outputs disabled");
        check(mismatch_fault == 4'b0000 && short_fault == 4'b0000,
              "reset clears all fault masks");

        command_in = 8'hA5;
        command_valid = 1'b1;
        tick();
        command_valid = 1'b0;
        check(channel_enable == 4'b1111, "valid command enables all healthy channels");
        check(channel_command == {4{8'hA5}}, "command fans out identically to all channels");

        command_echo = {4{8'hA5}};
        echo_valid = 4'b1111;
        driver_current[0*CURRENT_WIDTH +: CURRENT_WIDTH] = CURRENT_LIMIT;
        tick();
        echo_valid = 4'b0000;
        driver_current = {(4*CURRENT_WIDTH){1'b0}};
        check(mismatch_fault == 4'b0000, "matching echoes do not fault");
        check(short_fault == 4'b0000, "current exactly at limit does not fault");
        check(!fault_interrupt, "no fault leaves interrupt low");

        command_echo[1*CMD_WIDTH +: CMD_WIDTH] = 8'hA4;
        echo_valid = 4'b0010;
        tick();
        echo_valid = 4'b0000;
        check(mismatch_fault == 4'b0010, "channel one mismatch latches only its bit");
        check(channel_enable == 4'b1101, "mismatching channel is isolated");
        check(fault_interrupt, "mismatch asserts interrupt");

        command_echo[2*CMD_WIDTH +: CMD_WIDTH] = 8'hA7;
        echo_valid = 4'b0100;
        driver_current[3*CURRENT_WIDTH +: CURRENT_WIDTH] = 8'd101;
        tick();
        echo_valid = 4'b0000;
        check(mismatch_fault == 4'b0110, "second mismatch is captured independently");
        check(short_fault == 4'b1100, "stuck-on echo and overcurrent latch short faults");
        check(channel_enable == 4'b0001, "faulted channels are removed from output enable");
        check(fault_interrupt, "multiple fault types keep interrupt asserted");

        command_echo = {4{8'hA5}};
        driver_current = {(4*CURRENT_WIDTH){1'b0}};
        echo_valid = 4'b1111;
        tick();
        echo_valid = 4'b0000;
        check(mismatch_fault == 4'b0110 && short_fault == 4'b1100,
              "fault masks remain sticky after inputs recover");
        check(fault_interrupt, "sticky faults keep interrupt asserted");

        rst_n = 1'b0;
        #1;
        check(mismatch_fault == 4'b0000 && short_fault == 4'b0000,
              "active-low reset clears sticky faults");
        check(!fault_interrupt && channel_enable == 4'b0000,
              "reset clears interrupt and output enables");

        $display("PASS: %0d rod-control RTL checks", checks);
        $finish;
    end
endmodule
