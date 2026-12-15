`timescale 1ns/1ps

module tb_stepper4_bresenham;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst_n = 0, start = 0;
    reg signed [7:0] dx = 0, dy = 0, dz = 0, da = 0;
    reg [31:0] tick_period_cycles = 6;
    wire ready, busy, done, command_error, master_tick;
    wire step_x, dir_x, step_y, dir_y, step_z, dir_z, step_a, dir_a;
    integer rises_x=0, rises_y=0, rises_z=0, rises_a=0;
    integer high_x=0, high_y=0, high_z=0, high_a=0;
    integer prev_x=0, prev_y=0, prev_z=0, prev_a=0;
    integer ticks=0, cycles=0, last_tick_cycle=-1, expected_period=0;

    stepper4_bresenham #(.STEP_W(8), .STEP_HIGH_CYCLES(2)) dut (
        .clk(clk), .rst_n(rst_n), .start(start), .dx(dx), .dy(dy), .dz(dz), .da(da),
        .tick_period_cycles(tick_period_cycles), .ready(ready), .busy(busy), .done(done),
        .command_error(command_error), .master_tick(master_tick),
        .step_x(step_x), .dir_x(dir_x), .step_y(step_y), .dir_y(dir_y),
        .step_z(step_z), .dir_z(dir_z), .step_a(step_a), .dir_a(dir_a)
    );

    always @(posedge clk) begin
        cycles = cycles + 1;
        if (!rst_n) begin
            prev_x=0; prev_y=0; prev_z=0; prev_a=0;
            high_x=0; high_y=0; high_z=0; high_a=0;
        end else begin
            if (step_x && !prev_x) rises_x=rises_x+1;
            if (step_y && !prev_y) rises_y=rises_y+1;
            if (step_z && !prev_z) rises_z=rises_z+1;
            if (step_a && !prev_a) rises_a=rises_a+1;
            if (step_x) high_x=high_x+1; else if (prev_x) begin if (high_x != 2) $fatal(1,"X pulse width %0d",high_x); high_x=0; end
            if (step_y) high_y=high_y+1; else if (prev_y) begin if (high_y != 2) $fatal(1,"Y pulse width %0d",high_y); high_y=0; end
            if (step_z) high_z=high_z+1; else if (prev_z) begin if (high_z != 2) $fatal(1,"Z pulse width %0d",high_z); high_z=0; end
            if (step_a) high_a=high_a+1; else if (prev_a) begin if (high_a != 2) $fatal(1,"A pulse width %0d",high_a); high_a=0; end
            if (!step_x && !prev_x) high_x=0;
            if (!step_y && !prev_y) high_y=0;
            if (!step_z && !prev_z) high_z=0;
            if (!step_a && !prev_a) high_a=0;
            prev_x=step_x; prev_y=step_y; prev_z=step_z; prev_a=step_a;
            if (master_tick) begin
                ticks=ticks+1;
                if (last_tick_cycle >= 0 && cycles-last_tick_cycle != expected_period)
                    $fatal(1,"tick interval %0d expected %0d",cycles-last_tick_cycle,expected_period);
                last_tick_cycle=cycles;
            end
        end
    end

    task reset_counts;
        begin
            rises_x=0; rises_y=0; rises_z=0; rises_a=0; ticks=0;
            last_tick_cycle=-1; high_x=0; high_y=0; high_z=0; high_a=0;
        end
    endtask

    task wait_done;
        integer timeout;
        begin
            timeout=0;
            while (!done && timeout < 10000) begin @(negedge clk); timeout=timeout+1; end
            if (!done) $fatal(1,"command timeout");
            @(negedge clk);
            if (!ready || busy) $fatal(1,"handshake did not return ready");
        end
    endtask

    initial begin
        repeat (3) @(negedge clk); rst_n=1;
        repeat (2) @(negedge clk);

        // Four-axis mixed-sign path, plus an ignored start while the command is busy.
        reset_counts(); expected_period=6; tick_period_cycles=6;
        dx=7; dy=-4; dz=2; da=1; start=1;
        @(negedge clk); start=0;
        wait (master_tick); @(negedge clk);
        dx=1; dy=1; dz=1; da=1; start=1;
        @(negedge clk); start=0;
        wait_done();
        if (rises_x!=7 || rises_y!=4 || rises_z!=2 || rises_a!=1 || ticks!=7)
            $fatal(1,"mixed vector counts X/Y/Z/A=%0d/%0d/%0d/%0d ticks=%0d",rises_x,rises_y,rises_z,rises_a,ticks);
        if (dir_x!==0 || dir_y!==1 || dir_z!==0 || dir_a!==0) $fatal(1,"mixed vector direction error");

        // Reverse signs and signed minimum magnitude must not overflow.
        reset_counts(); expected_period=3; tick_period_cycles=3;
        dx=-128; dy=0; dz=0; da=0; start=1;
        @(negedge clk); start=0;
        wait_done();
        if (rises_x!=128 || ticks!=128 || dir_x!==1) $fatal(1,"minimum negative delta failed: %0d",rises_x);

        // Zero move completes immediately and emits no pulses.
        reset_counts(); dx=0; dy=0; dz=0; da=0; start=1;
        @(negedge clk); start=0;
        if (!done) begin @(negedge clk); if (!done) $fatal(1,"zero vector did not complete"); end
        if (rises_x || rises_y || rises_z || rises_a) $fatal(1,"zero move emitted a pulse");
        @(negedge clk);

        // Illegal spacing produces an error and never starts the engine.
        dx=1; tick_period_cycles=2; start=1;
        @(negedge clk); start=0;
        if (!command_error || busy || !ready) $fatal(1,"short period was not rejected");
        @(negedge clk);
        $display("PASS: mixed-axis DDA, directions, signed minimum, zero move, busy-start ignore, pulse width, period spacing, and rejection");
        $finish;
    end
endmodule
