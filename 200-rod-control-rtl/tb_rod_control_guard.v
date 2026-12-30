`timescale 1ns/1ps

module tb_rod_control_guard;
    localparam integer CMD_WIDTH = 8;
    localparam integer CURRENT_WIDTH = 8;
    localparam [CURRENT_WIDTH-1:0] CURRENT_LIMIT = 8'd100;
    localparam integer SETTLE = 4;
    localparam integer TIMEOUT = 16;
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
    wire [3:0] timeout_fault;
    wire fault_interrupt;
    wire [3:0] default_short;
    integer checks = 0;
    integer n;
    integer k;

    always #5 clk = ~clk;

    rod_control_guard #(
        .CMD_WIDTH(CMD_WIDTH),
        .CURRENT_WIDTH(CURRENT_WIDTH),
        .CURRENT_LIMIT(CURRENT_LIMIT),
        .ECHO_SETTLE(SETTLE),
        .ECHO_TIMEOUT(TIMEOUT)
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
        .timeout_fault(timeout_fault),
        .fault_interrupt(fault_interrupt)
    );

    // Same inputs, default parameters: the default must be able to detect overcurrent.
    rod_control_guard dut_default (
        .clk(clk), .rst_n(rst_n), .command_valid(1'b0), .command_in(8'h00), .echo_valid(4'b0000),
        .command_echo(32'd0), .driver_current(driver_current), .channel_enable(), .channel_command(),
        .mismatch_fault(), .short_fault(default_short), .timeout_fault(), .fault_interrupt()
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

    task automatic send;
        input [CMD_WIDTH-1:0] value;
        begin
            command_in = value;
            command_valid = 1'b1;
            tick();
            command_valid = 1'b0;
        end
    endtask

    task automatic restart;
        begin
            rst_n = 1'b0;
            echo_valid = 4'b0000;
            driver_current = {(4*CURRENT_WIDTH){1'b0}};
            tick();
            rst_n = 1'b1;
        end
    endtask

    // Restart, send a command and let every channel echo it until echoes are judged.
    task automatic start;
        input [CMD_WIDTH-1:0] value;
        begin
            restart();
            send(value);
            command_echo = {4{value}};
            echo_valid = 4'b1111;
            repeat (SETTLE + 1) tick();
            check(channel_enable == 4'b1111 && !fault_interrupt, "healthy start");
        end
    endtask

    initial begin
        // --- Sequence shown in docs/img/waveform.png and on the site ---
        tick();
        rst_n = 1'b1;
        tick();
        check(channel_enable == 4'b0000, "reset leaves all outputs disabled");
        check(mismatch_fault == 4'b0000 && short_fault == 4'b0000 && timeout_fault == 4'b0000,
              "reset clears all fault masks");

        send(8'hA5);
        check(channel_enable == 4'b1111, "valid command enables all healthy channels");
        check(channel_command == {4{8'hA5}}, "command fans out identically to all channels");
        command_echo = {4{8'hA5}};
        echo_valid = 4'b1111;
        driver_current[0*CURRENT_WIDTH +: CURRENT_WIDTH] = CURRENT_LIMIT;
        repeat (SETTLE + 1) tick();
        driver_current = {(4*CURRENT_WIDTH){1'b0}};
        check(mismatch_fault == 4'b0000, "matching echoes do not fault");
        check(short_fault == 4'b0000, "current exactly at limit does not fault");
        check(!fault_interrupt, "no fault leaves interrupt low");

        // A dropped bit is a mismatch, not a short.
        command_echo[1*CMD_WIDTH +: CMD_WIDTH] = 8'hA4;
        tick();
        check(mismatch_fault == 4'b0010 && short_fault == 4'b0000, "channel one mismatch latches only its bit");
        check(channel_enable == 4'b1101, "mismatching channel is isolated");
        check(channel_command == 32'hA5A500A5, "isolated channel sends no command");
        check(fault_interrupt, "mismatch asserts interrupt");

        command_echo[2*CMD_WIDTH +: CMD_WIDTH] = 8'hA7;
        driver_current[3*CURRENT_WIDTH +: CURRENT_WIDTH] = 8'd101;
        tick();
        check(mismatch_fault == 4'b0110, "second mismatch is captured independently");
        check(short_fault == 4'b1100, "stuck-on echo and overcurrent latch short faults");
        check(channel_enable == 4'b0001, "faulted channels are removed from output enable");

        command_echo = {4{8'hA5}};
        driver_current = {(4*CURRENT_WIDTH){1'b0}};
        repeat (3) tick();
        check(mismatch_fault == 4'b0110 && short_fault == 4'b1100,
              "fault masks remain sticky after inputs recover");
        check(fault_interrupt, "sticky faults keep interrupt asserted");

        rst_n = 1'b0;
        #1;
        check(mismatch_fault == 4'b0000 && short_fault == 4'b0000,
              "active-low reset clears sticky faults");
        check(!fault_interrupt && channel_enable == 4'b0000,
              "reset clears interrupt and output enables");

        // --- Command changes with late echoes ---
        for (n = 1; n <= SETTLE; n = n + 1) begin
            start(8'hA5);
            send(8'h5A);
            check(channel_command == {4{8'h5A}}, "new command replaces the old one");
            repeat (n) tick();
            command_echo = {4{8'h5A}};
            repeat (SETTLE + 2) tick();
            check(channel_enable == 4'b1111 && !fault_interrupt, "echo lag within settling is healthy");
        end
        start(8'hA5);
        send(8'h5A);
        repeat (SETTLE + 1) tick();
        check(mismatch_fault == 4'b1111, "old echo after settling is a fault");

        // Repeating a command must not stop echoes from being judged.
        start(8'hA5);
        command_in = 8'hA5;
        command_valid = 1'b1;
        repeat (3) tick();
        check(!fault_interrupt, "repeated command is healthy");
        command_echo[3*CMD_WIDTH +: CMD_WIDTH] = 8'hA4;
        tick();
        check(mismatch_fault == 4'b1000, "repeated command does not hide a mismatch");
        command_valid = 1'b0;

        // --- Missing echoes ---
        for (k = 0; k < 4; k = k + 1) begin
            start(8'hA5);
            echo_valid = 4'b1111 & ~(4'b0001 << k);
            repeat (TIMEOUT - 1) tick();
            check(!fault_interrupt, "silence below the timeout is allowed");
            tick();
            check(timeout_fault == (4'b0001 << k) && fault_interrupt, "silent channel times out");
            check(channel_enable == (4'b1111 & ~(4'b0001 << k)), "silent channel is isolated");
        end
        echo_valid = 4'b1111;
        tick();
        check(timeout_fault == 4'b1000, "timeout stays latched when echoes return");

        start(8'hA5);
        // The first command's clock edge still sees one good echo of the old command.
        for (n = 0; n <= TIMEOUT; n = n + 1) send(n[0] ? 8'hA5 : 8'h5A);
        check(timeout_fault == 4'b1111, "constant command changes cannot hide missing checks");

        start(8'hA5);
        repeat (3) begin
            echo_valid = 4'b0000;
            repeat (TIMEOUT - 1) tick();
            echo_valid = 4'b1111;
            tick();
        end
        check(!fault_interrupt, "an echo on the last allowed clock is in time");

        // --- Unknown echo and current values ---
        start(8'hA5);
        command_echo[1*CMD_WIDTH +: CMD_WIDTH] = 8'hxx;
        tick();
        check(mismatch_fault == 4'b0010, "unknown echo is a fault");
        start(8'hA5);
        driver_current[2*CURRENT_WIDTH +: CURRENT_WIDTH] = 8'hxx;
        tick();
        check(short_fault == 4'b0100, "unknown current is a fault");

        // --- Output already on before any command ---
        restart();
        command_echo = 32'h00800000;
        echo_valid = 4'b1111;
        repeat (SETTLE + 1) tick();
        check(short_fault == 4'b0100 && mismatch_fault == 4'b0100, "stuck-on output found before any command");
        send(8'hA5);
        check(channel_enable == 4'b1011, "stuck-on channel is not enabled");

        // --- One corrupted command copy ---
        start(8'hA5);
        command_echo = 32'hA5A5FFA5; // the channel faithfully echoes its corrupted copy
        force dut.copy[1].command.q = 8'hFF;
        tick();
        release dut.copy[1].command.q;
        check(mismatch_fault == 4'b0010, "only the corrupted copy is blamed");
        check(channel_command == 32'hA5A500A5, "other channels keep the right command");
        start(8'hA5);
        echo_valid = 4'b0000;
        force dut.copy[3].command.q = 8'h25;
        tick();
        release dut.copy[3].command.q;
        check(mismatch_fault == 4'b1000, "corrupted copy found without an echo");

        // --- Default overcurrent limit ---
        restart();
        driver_current[0 +: CURRENT_WIDTH] = 8'd127;
        driver_current[CURRENT_WIDTH +: CURRENT_WIDTH] = 8'd128;
        tick();
        check(default_short == 4'b0010, "default limit is half scale");
        check(short_fault == 4'b0011 && fault_interrupt, "overcurrent alone asserts interrupt");

        $display("PASS: %0d rod-control RTL checks", checks);
        $finish;
    end
endmodule
