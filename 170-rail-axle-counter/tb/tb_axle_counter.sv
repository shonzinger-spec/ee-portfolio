`timescale 1ns/1ps

module tb_axle_counter;
    reg clk = 1'b0;
    reg reset = 1'b1;
    reg entry_a = 1'b0;
    reg entry_b = 1'b0;
    reg exit_a = 1'b0;
    reg exit_b = 1'b0;
    wire [2:0] count_in;
    wire [2:0] count_out;
    wire [2:0] occupancy_count;
    wire fault;
    wire signal_lockout;
    integer i;

    always #5 clk = ~clk;

    axle_counter_block #(.FILTER_TICKS(3), .SEQUENCE_TIMEOUT(24),
                         .COUNT_WIDTH(3), .MAX_AXLES(4)) dut (
        .clk(clk), .reset(reset),
        .entry_sensor_a_async(entry_a), .entry_sensor_b_async(entry_b),
        .exit_sensor_a_async(exit_a), .exit_sensor_b_async(exit_b),
        .count_in(count_in), .count_out(count_out),
        .occupancy_count(occupancy_count), .fault(fault),
        .signal_lockout(signal_lockout)
    );

    task automatic wait_clocks(input integer count);
        begin repeat (count) @(posedge clk); #1; end
    endtask

    task automatic entry_forward;
        begin entry_a=1; wait_clocks(8); entry_b=1; wait_clocks(8);
              entry_a=0; wait_clocks(8); entry_b=0; wait_clocks(8); end
    endtask
    task automatic entry_reverse;
        begin entry_b=1; wait_clocks(8); entry_a=1; wait_clocks(8);
              entry_b=0; wait_clocks(8); entry_a=0; wait_clocks(8); end
    endtask
    task automatic exit_forward;
        begin exit_a=1; wait_clocks(8); exit_b=1; wait_clocks(8);
              exit_a=0; wait_clocks(8); exit_b=0; wait_clocks(8); end
    endtask
    task automatic exit_reverse;
        begin exit_b=1; wait_clocks(8); exit_a=1; wait_clocks(8);
              exit_b=0; wait_clocks(8); exit_a=0; wait_clocks(8); end
    endtask
    task automatic reset_dut;
        begin
            entry_a=0; entry_b=0; exit_a=0; exit_b=0; reset=1;
            wait_clocks(3); reset=0; wait_clocks(8);
        end
    endtask

    initial begin
        wait_clocks(3);
        if (!signal_lockout) $fatal(1, "reset must hold signal lockout");
        reset=0; wait_clocks(8);
        if (signal_lockout || fault || occupancy_count != 0) $fatal(1, "reset state not clear");

        entry_a=1; wait_clocks(8);
        if (!signal_lockout || occupancy_count != 0 || fault)
            $fatal(1, "pending sensor sequence did not hold lockout");
        entry_b=1; wait_clocks(8); entry_a=0; wait_clocks(8); entry_b=0; wait_clocks(8);
        if (count_in != 1 || occupancy_count != 1 || !signal_lockout || fault)
            $fatal(1, "forward entry failed");
        exit_forward();
        if (count_out != 1 || occupancy_count != 0 || signal_lockout || fault)
            $fatal(1, "forward exit failed to clear block");

        exit_reverse();
        if (count_in != 2 || occupancy_count != 1 || !signal_lockout || fault)
            $fatal(1, "reverse entry failed");
        entry_reverse();
        if (count_out != 2 || occupancy_count != 0 || signal_lockout || fault)
            $fatal(1, "reverse exit failed");

        // A one-clock EMI/jitter pulse must be rejected by the parallel input filters.
        entry_a=1; wait_clocks(1); entry_a=0; wait_clocks(40);
        if (count_in != 2 || fault || signal_lockout) $fatal(1, "short jitter pulse was counted or faulted");

        // Multiple wheel passages are counted one-for-one before the block clears.
        entry_forward(); entry_forward();
        if (count_in != 4 || occupancy_count != 2 || !signal_lockout || fault)
            $fatal(1, "multiple axle count failed");
        exit_forward(); exit_forward();
        if (count_out != 4 || occupancy_count != 0 || signal_lockout || fault)
            $fatal(1, "multiple axle clear failed");

        // Missing the second sensor edge is a latched fault and fail-safe lockout.
        entry_a=1; wait_clocks(10); wait_clocks(30);
        if (!fault || !signal_lockout) $fatal(1, "incomplete sequence did not latch lockout");

        // An exit without a counted entry must not underflow the occupancy counter.
        reset_dut(); exit_forward();
        if (!fault || !signal_lockout || occupancy_count != 0) $fatal(1, "occupancy underflow was not rejected");

        // Exceeding the configured block capacity faults instead of wrapping the count.
        reset_dut();
        for (i=0; i<5; i=i+1) entry_forward();
        if (!fault || !signal_lockout || occupancy_count != 4) $fatal(1, "occupancy overflow was not rejected");

        $display("PASS: directional counts, jitter rejection, timeout, underflow, overflow and lockout");
        $finish;
    end
endmodule
