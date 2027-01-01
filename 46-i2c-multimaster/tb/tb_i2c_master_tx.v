`timescale 1ns/1ps
// Two masters with unrelated clocks share a bus with a slave that acknowledges,
// stretches the clock, and decodes what was really sent.
module tb_i2c_master_tx;
    reg clk_a=0, clk_b=0, reset=1, reset_b=0;
    real period_b=10.0;
    always #5 clk_a=~clk_a;
    always #(period_b/2.0) clk_b=~clk_b;
    reg start_a=0, start_b=0;
    reg [7:0] data_a=8'ha0, data_b=8'h80;
    reg [15:0] half_a=8, half_b=8;
    tri1 scl_ab, sda_ab;
    wire busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a,busbusy_a;
    wire busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b,busbusy_b;
    i2c_master_tx #(.IDLE_CLOCKS(16'd200)) master_a(clk_a,reset,start_a,data_a,half_a,busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a,busbusy_a,scl_ab,sda_ab);
    i2c_master_tx #(.IDLE_CLOCKS(16'd200)) master_b(clk_b,reset || reset_b,start_b,data_b,half_b,busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b,busbusy_b,scl_ab,sda_ab);

    // ---- slave and bus decoder: watches only the two wires ----
    reg slave_ack=1, slave_sda_low=0, slave_scl_low=0;
    integer stretch=0;
    assign sda_ab = slave_sda_low ? 1'b0 : 1'bz;
    assign scl_ab = slave_scl_low ? 1'b0 : 1'bz;
    reg [7:0] sent [0:15];
    reg [9:0] word;
    integer bits=0, messages=0, starts=0;
    reg active=0;
    time last_scl=0, last_fall=0, last_stop=0;
    integer min_high=100000, min_low=100000, min_hold=100000, min_free=100000;
    always @(posedge scl_ab) begin
        if (active) begin
            word = {word[8:0], sda_ab === 1'b1}; bits = bits + 1;
            if ($time-last_scl < min_low) min_low = $time-last_scl;
        end
        last_scl = $time;
    end
    always @(negedge scl_ab) begin
        if (active && bits > 0 && $time-last_scl < min_high) min_high = $time-last_scl;
        last_scl = $time; last_fall = $time;
        if (active) begin
            slave_sda_low <= #3 (slave_ack && bits == 8);
            if (stretch > 0 && bits == 4) begin slave_scl_low = 1; slave_scl_low <= #(stretch) 0; end
        end
    end
    always @(negedge sda_ab) if (scl_ab === 1'b1 && !reset) begin
        if (active) $fatal(1, "SDA fell while SCL was high inside a message");
        if (last_stop != 0 && $time-last_stop < min_free) min_free = $time-last_stop;
        active = 1; bits = 0; starts = starts + 1;
    end
    always @(posedge sda_ab) if (scl_ab === 1'b1 && !reset) begin
        // The rising SCL before a STOP is counted as one more bit.
        if (!active || bits != 10) $fatal(1, "STOP after %0d clocks", bits);
        sent[messages] = word[9:2]; messages = messages + 1; active = 0; last_stop = $time;
    end
    always @(sda_ab) if (active && scl_ab === 1'b0 && $time > last_fall && !slave_sda_low && bits != 9
                         && $time-last_fall < min_hold) min_hold = $time-last_fall;

    // ---- what each master reported ----
    integer dones_a, dones_b, losts_a, losts_b, acks_a, acks_b;
    always @(posedge clk_a) if (!reset) begin
        if (done_a && active) $fatal(1, "A reported done before the STOP");
        if (done_a) begin dones_a=dones_a+1; if (ack_a) acks_a=acks_a+1; end
        if (lost_a) losts_a=losts_a+1;
    end
    always @(posedge clk_b) if (!reset) begin
        if (done_b && active) $fatal(1, "B reported done before the STOP");
        if (done_b) begin dones_b=dones_b+1; if (ack_b) acks_b=acks_b+1; end
        if (lost_b) losts_b=losts_b+1;
    end

    task clear;
        begin dones_a=0; dones_b=0; losts_a=0; losts_b=0; acks_a=0; acks_b=0; messages=0; starts=0; end
    endtask
    task request_a; begin @(negedge clk_a); start_a=1; wait (busy_a); @(negedge clk_a); start_a=0; end endtask
    task request_b; begin @(negedge clk_b); start_b=1; wait (busy_b); @(negedge clk_b); start_b=0; end endtask
    task settle;
        begin
            wait (!busy_a && !busy_b && !active);
            wait (!busbusy_a && !busbusy_b);
            if (scl_ab !== 1'b1 || sda_ab !== 1'b1) $fatal(1, "lines not released");
        end
    endtask

    // Ask both masters to send, the second one later by delay ns, and check the wires.
    reg [7:0] low_byte;
    integer contested=0, separate=0;
    task contest(input integer delay, input b_first);
        begin
            clear;
            // New speeds change how long each master waits for a free bus.
            #1000 wait (!busbusy_a && !busbusy_b);
            fork
                begin if (b_first) #(delay); request_a; end
                begin if (!b_first) #(delay); request_b; end
            join
            settle;
            low_byte = (data_a < data_b) ? data_a : data_b;
            if (messages == 1) begin
                contested = contested + 1;
                if (sent[0] !== low_byte) $fatal(1, "wires carried %h, expected %h", sent[0], low_byte);
                if (dones_a != (data_a == low_byte) || losts_a != (data_a != low_byte) ||
                    dones_b != (data_b == low_byte) || losts_b != (data_b != low_byte))
                    $fatal(1, "wrong outcome for %h and %h: done %0d %0d lost %0d %0d", data_a, data_b, dones_a, dones_b, losts_a, losts_b);
            end else begin
                separate = separate + 1;
                // When both ask within a few clocks, either may be first.
                if (messages != 2 || !((sent[0] === data_a && sent[1] === data_b && (!b_first || delay < 100)) ||
                                       (sent[0] === data_b && sent[1] === data_a && (b_first || delay < 100))))
                    $fatal(1, "late request did not wait its turn: %0d messages", messages);
                if (dones_a != 1 || dones_b != 1 || losts_a != 0 || losts_b != 0) $fatal(1, "a message on a shared bus was lost");
            end
            if (starts != messages) $fatal(1, "%0d STARTs for %0d messages", starts, messages);
            if (acks_a != (slave_ack ? dones_a : 0) || acks_b != (slave_ack ? dones_b : 0)) $fatal(1, "acknowledge reported wrongly");
        end
    endtask

    integer i, seed=7, half;
    initial begin
        clear;
        repeat (4) @(posedge clk_a); @(negedge clk_a); reset=0;
        wait (!busbusy_a && !busbusy_b);
        // Same start, same speed: A sends 1 where B sends 0 and must let go.
        contest(0, 0);
        if (contested != 1 || losts_a != 1 || dones_b != 1) $fatal(1, "B should have won");
        slave_ack=0; contest(0, 0); slave_ack=1;
        data_a=8'h3c; data_b=8'h3c; contest(0, 0);
        if (dones_a != 1 || dones_b != 1) $fatal(1, "equal bytes should both finish");
        // Timing with one speed.
        min_high=100000; min_low=100000; min_hold=100000; min_free=100000;
        half_a=20; half_b=20; clear; data_a=8'h55; request_a; settle; request_a; settle;
        if (messages != 2 || sent[0] !== 8'h55) $fatal(1, "single master failed");
        if (min_high < 200 || min_low < 200 || min_high > 240 || min_low > 240) $fatal(1, "SCL halves wrong: high %0d low %0d", min_high, min_low);
        if (min_hold < 90) $fatal(1, "SDA changed %0d ns after SCL fell", min_hold);
        if (min_free < 200) $fatal(1, "bus free for only %0d ns", min_free);
        // A slave that holds SCL low must still get a full high half afterwards.
        stretch=700; clear; request_a; settle; stretch=0;
        if (messages != 1 || min_high < 200) $fatal(1, "high half after stretching only %0d ns", min_high);
        // A half period below the minimum is raised to it.
        half_a=0; clear; min_high=100000; request_a; settle;
        if (messages != 1 || min_high < 80) $fatal(1, "minimum half period not applied");
        // Random bytes, speeds, clocks, start times, acknowledges and clock stretching.
        for (i=0; i<1500; i=i+1) begin
            data_a=$random(seed); data_b=(i%8==0) ? data_a : (i%3==0) ? data_a ^ (8'h01 << (i/3%8)) : $random(seed);
            half_a=8+($random(seed)&31); half_b=(i%4==0) ? half_a : 8+($random(seed)&31);
            period_b=7.3+($random(seed)&63)/10.0;
            slave_ack=(i%5!=0); stretch=(i%6==0) ? 700 : 0;
            contest((i%2==0) ? ($random(seed)&31) : ($random(seed)&8191), i%4>1);
        end
        if (contested < 300 || separate < 300) $fatal(1, "random cases unbalanced: %0d %0d", contested, separate);
        // Reset while another master is sending: the bus must still be respected.
        stretch=0; slave_ack=1; period_b=10.0; half_a=12; half_b=12; data_a=8'hff; data_b=8'hc3; clear;
        fork
            request_a;
            begin
                wait (active && bits == 2); reset_b=1; repeat (3) @(negedge clk_b); reset_b=0; request_b;
            end
        join
        settle;
        if (messages != 2 || sent[0] !== 8'hff || sent[1] !== 8'hc3) $fatal(1, "a restarted master broke into a message");
        $display("PASS: %0d contested and %0d separate messages", contested, separate);
        $finish;
    end
    initial begin #100_000_000; $fatal(1, "testbench timeout"); end
endmodule
