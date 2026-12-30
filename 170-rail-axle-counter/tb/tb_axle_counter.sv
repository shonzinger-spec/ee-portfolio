`timescale 1ns/1ps

module tb_axle_counter;
    reg clk = 1'b0;
    reg reset = 1'b1;
    reg entry_a = 1'b0;
    reg entry_b = 1'b0;
    reg exit_a = 1'b0;
    reg exit_b = 1'b0;
    reg [3:0] sensor_ok = 4'b1111;
    reg verified_clear = 1'b0;
    wire [2:0] count_in;
    wire [2:0] count_out;
    wire [2:0] occupancy_count;
    wire awaiting_verification;
    wire fault;
    wire signal_lockout;
    integer checks = 0;
    integer i;
    integer true_inside = 0;   // reference model: axles physically past or over a boundary
    reg watch = 1'b0;

    always #5 clk = ~clk;

    axle_counter_block #(.FILTER_TICKS(3), .SEQUENCE_TIMEOUT(24),
                         .COUNT_WIDTH(3), .MAX_AXLES(4)) dut (
        .clk(clk), .reset(reset),
        .entry_sensor_a_async(entry_a), .entry_sensor_b_async(entry_b),
        .exit_sensor_a_async(exit_a), .exit_sensor_b_async(exit_b),
        .sensor_ok_async(sensor_ok), .section_verified_clear(verified_clear),
        .count_in(count_in), .count_out(count_out),
        .occupancy_count(occupancy_count), .awaiting_verification(awaiting_verification),
        .fault(fault), .signal_lockout(signal_lockout)
    );

    task automatic check(input condition, input [8*90-1:0] message);
        begin
            checks = checks + 1;
            if (condition !== 1'b1) begin
                $display("FAIL: %0s at t=%0t", message, $time);
                $fatal(1);
            end
        end
    endtask

    // Whenever watched, the section must never show clear with an axle inside.
    always @(posedge clk) #2
        if (watch && true_inside > 0 && signal_lockout !== 1'b1) begin
            $display("FAIL: section shown clear with an axle inside at t=%0t", $time);
            $fatal(1);
        end

    task automatic wait_clocks(input integer count);
        begin repeat (count) @(posedge clk); #1; end
    endtask

    // Set the four sensors {entry_a, entry_b, exit_a, exit_b} and wait.
    task automatic sensors(input [3:0] value, input integer clocks);
        begin {entry_a, entry_b, exit_a, exit_b} = value; wait_clocks(clocks); end
    endtask

    task automatic entry_forward;
        begin sensors(4'b1000, 8); sensors(4'b1100, 8); true_inside = true_inside + 1;
              sensors(4'b0100, 8); sensors(4'b0000, 8); end
    endtask
    task automatic entry_reverse;
        begin sensors(4'b0100, 8); sensors(4'b1100, 8); sensors(4'b1000, 8);
              true_inside = true_inside - 1; sensors(4'b0000, 8); end
    endtask
    task automatic exit_forward;
        begin sensors(4'b0010, 8); sensors(4'b0011, 8); sensors(4'b0001, 8);
              true_inside = true_inside - 1; sensors(4'b0000, 8); end
    endtask
    task automatic exit_reverse;
        begin sensors(4'b0001, 8); sensors(4'b0011, 8); true_inside = true_inside + 1;
              sensors(4'b0010, 8); sensors(4'b0000, 8); end
    endtask
    task automatic press;
        begin verified_clear = 1'b1; wait_clocks(1); verified_clear = 1'b0; wait_clocks(1); end
    endtask
    task automatic restart;
        begin
            watch = 1'b0; true_inside = 0; sensor_ok = 4'b1111; verified_clear = 1'b0;
            reset = 1'b1; sensors(4'b0000, 3); reset = 1'b0; wait_clocks(8);
            check(signal_lockout && !fault, "after reset the section is unproven");
            press();
            check(!signal_lockout && !fault, "verified empty section is clear");
            watch = 1'b1;
        end
    endtask

    initial begin
        // --- Sequence shown in docs/img/waveform.png and on the site ---
        wait_clocks(3);
        check(signal_lockout, "reset must hold signal lockout");
        reset = 1'b0; wait_clocks(8);
        check(signal_lockout && awaiting_verification && !fault, "reset alone must not show clear");
        press();
        check(!signal_lockout && !fault && occupancy_count == 0, "verified empty section is clear");
        watch = 1'b1;

        entry_a = 1; wait_clocks(8);
        check(signal_lockout && occupancy_count == 0 && !fault, "wheel on the first sensor holds lockout");
        entry_b = 1; true_inside = 1; wait_clocks(8); entry_a = 0; wait_clocks(8); entry_b = 0; wait_clocks(8);
        check(count_in == 1 && occupancy_count == 1 && signal_lockout && !fault, "forward entry");
        exit_forward();
        check(count_out == 1 && occupancy_count == 0 && !signal_lockout && !fault, "forward exit clears");

        // --- Reverse travel ---
        exit_reverse();
        check(count_in == 2 && occupancy_count == 1 && signal_lockout && !fault, "reverse entry");
        entry_reverse();
        check(count_out == 2 && occupancy_count == 0 && !signal_lockout && !fault, "reverse exit");

        // --- A wheel that turns back at any point is not counted ---
        entry_forward();
        sensors(4'b0010, 8); sensors(4'b0011, 8); sensors(4'b0010, 8); sensors(4'b0000, 8);
        check(occupancy_count == 1 && count_out == 2 && signal_lockout && !fault, "turned back over exit A+B");
        sensors(4'b0010, 8); sensors(4'b0011, 8); sensors(4'b0001, 8); sensors(4'b0011, 8);
        sensors(4'b0010, 8); sensors(4'b0000, 8);
        check(occupancy_count == 1 && count_out == 2 && signal_lockout && !fault, "turned back over exit B");
        sensors(4'b0010, 8); sensors(4'b0011, 8); sensors(4'b0010, 8); sensors(4'b0011, 8);
        sensors(4'b0001, 8); true_inside = 0; sensors(4'b0000, 8);
        check(occupancy_count == 0 && count_out == 3 && !signal_lockout && !fault, "rocks over exit, then leaves once");
        sensors(4'b1000, 8); sensors(4'b1100, 8); sensors(4'b1000, 8); sensors(4'b0000, 8);
        check(occupancy_count == 0 && !signal_lockout && !fault, "turned back at entry leaves the section clear");
        exit_reverse();
        sensors(4'b0100, 8); sensors(4'b1100, 8); sensors(4'b0100, 8); sensors(4'b0000, 8);
        check(occupancy_count == 1 && signal_lockout && !fault, "turned back while leaving by the entry");

        // --- Counting ---
        restart();
        sensors(4'b1000, 1); sensors(4'b0000, 40);
        check(count_in == 0 && !fault && !signal_lockout, "one-clock pulse is ignored");
        sensors(4'b1000, 2); sensors(4'b0000, 40);
        check(count_in == 0 && !fault && !signal_lockout, "two-clock pulse is ignored");
        entry_forward(); entry_forward();
        check(count_in == 2 && occupancy_count == 2 && signal_lockout && !fault, "two axles inside");
        exit_forward();
        check(occupancy_count == 1 && signal_lockout && !fault, "one of two axles left");
        exit_forward();
        check(occupancy_count == 0 && !signal_lockout && !fault, "both axles left");

        // Totals wrap; more traffic than they can hold must not cause a fault.
        for (i = 0; i < 20; i = i + 1) begin
            entry_forward(); exit_forward();
            check(occupancy_count == 0 && !signal_lockout && !fault, "long-running traffic");
        end

        // One axle completes entry on the same clock as another completes exit.
        entry_forward();
        sensors(4'b1010, 8); sensors(4'b1111, 8); sensors(4'b0101, 8); sensors(4'b0000, 8);
        check(occupancy_count == 1 && signal_lockout && !fault, "simultaneous entry and exit");
        exit_forward();
        check(occupancy_count == 0 && !signal_lockout && !fault, "clear after simultaneous passage");

        // --- Faults ---
        for (i = 0; i < 4; i = i + 1) begin
            restart();
            sensors(4'b0001 << i, 8); sensors(4'b0000, 8);
            check(fault && signal_lockout, "one sensor pulsing alone is a fault");
            restart();
            sensors(4'b0001 << i, 40);
            check(fault && signal_lockout, "one sensor stuck on is a fault");
            restart();
            sensor_ok[i] = 1'b0; wait_clocks(5);
            check(fault && signal_lockout, "sensor reporting unhealthy is a fault");
            sensor_ok = 4'b1111; wait_clocks(5); press();
            check(fault && signal_lockout, "fault stays until reset");
        end
        restart(); sensors(4'b1100, 8);
        check(fault && signal_lockout, "both entry sensors changing at once is a fault");
        restart(); sensors(4'b0011, 8);
        check(fault && signal_lockout, "both exit sensors changing at once is a fault");
        restart(); sensors(4'b1000, 8); sensors(4'b1100, 40);
        check(fault && signal_lockout, "wheel stopped over both sensors times out");

        restart(); watch = 1'b0; exit_forward(); // an axle that was never counted in
        check(fault && signal_lockout && occupancy_count == 0, "leaving an empty section is a fault");
        restart();
        for (i = 0; i < 4; i = i + 1) entry_forward();
        check(!fault && occupancy_count == 4, "section filled to capacity");
        entry_forward();
        check(fault && signal_lockout && occupancy_count == 4, "entry beyond capacity is a fault");
        restart(); entry_forward();
        force dut.occupancy_count = 3'd0; wait_clocks(2); release dut.occupancy_count;
        check(fault && signal_lockout, "corrupted occupancy count is a fault");

        // --- Reset with a train inside ---
        restart(); entry_forward(); entry_forward();
        verified_clear = 1'b1; reset = 1'b1; wait_clocks(3);
        reset = 1'b0; wait_clocks(20);
        check(signal_lockout && awaiting_verification, "button held through reset does not verify");
        verified_clear = 1'b0; wait_clocks(2);
        exit_forward();
        check(fault && signal_lockout, "an axle leaving after a reset shows the section was not empty");
        watch = 1'b0;
        reset = 1'b1; wait_clocks(3); reset = 1'b0; wait_clocks(8);
        entry_forward(); press();
        check(awaiting_verification, "cannot verify while an axle is counted inside");
        exit_forward();
        check(signal_lockout && occupancy_count == 0 && !fault, "still unproven after that axle leaves");
        sensors(4'b1000, 8); press();
        check(awaiting_verification, "cannot verify while a wheel is on a sensor");
        sensors(4'b1100, 8); sensors(4'b1000, 8); sensors(4'b0000, 8); press();
        check(!signal_lockout && !fault, "verified once empty");

        $display("PASS: %0d axle-counter checks", checks);
        $finish;
    end
endmodule
