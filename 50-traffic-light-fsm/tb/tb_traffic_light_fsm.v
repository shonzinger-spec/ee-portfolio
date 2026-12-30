`timescale 1ns/1ps
module tb_traffic_light_fsm;
    localparam integer GREEN=6, YELLOW=2, RED=2, MIN=3, START=5, HOLD=30;
    // Longest wait for a green: a held request, then min green, yellow and red, and the other axis.
    localparam integer LONGEST_WAIT=2*(HOLD+GREEN+YELLOW+RED+MIN)+START+8;
    reg clk=0, reset=1, emergency_ns=0, emergency_ew=0;
    wire ns_red,ns_yellow,ns_green,ew_red,ew_yellow,ew_green,stuck_ns,stuck_ew,lamp_fault;
    integer checks=0;
    traffic_light_fsm #(.NS_GREEN_TICKS(GREEN),.EW_GREEN_TICKS(GREEN),.YELLOW_TICKS(YELLOW),.ALL_RED_TICKS(RED),
                        .MIN_GREEN_TICKS(MIN),.START_RED_TICKS(START),.EMERGENCY_MAX_TICKS(HOLD)) dut(
        clk,reset,emergency_ns,emergency_ew,ns_red,ns_yellow,ns_green,ew_red,ew_yellow,ew_green,
        stuck_ns,stuck_ew,lamp_fault);

    // Same inputs, with a green longer than 16 bits and with zero-length intervals.
    wire long_ns_green, long_ew_green, zero_ns_green, zero_ew_green;
    traffic_light_fsm #(.NS_GREEN_TICKS(70000),.EW_GREEN_TICKS(6)) dut_long(.clk(clk),.reset(reset),.emergency_ns(1'b0),
        .emergency_ew(1'b0),.ns_green(long_ns_green),.ew_green(long_ew_green),.ns_red(),.ns_yellow(),.ew_red(),.ew_yellow(),
        .stuck_ns(),.stuck_ew(),.lamp_fault());
    traffic_light_fsm #(.NS_GREEN_TICKS(0),.EW_GREEN_TICKS(0),.YELLOW_TICKS(0),.ALL_RED_TICKS(0),.MIN_GREEN_TICKS(0),
        .START_RED_TICKS(0)) dut_zero(.clk(clk),.reset(reset),.emergency_ns(1'b0),.emergency_ew(1'b0),
        .ns_green(zero_ns_green),.ew_green(zero_ew_green),.ns_red(),.ns_yellow(),.ew_red(),.ew_yellow(),
        .stuck_ns(),.stuck_ew(),.lamp_fault());

    always #5 clk=~clk;

    task check(input condition, input [8*80-1:0] message);
        begin
            checks=checks+1;
            if (condition !== 1'b1) begin $display("FAIL: %0s at t=%0t", message, $time); $fatal(1); end
        end
    endtask

    // --- Independent rules, checked on every clock from the lamp outputs alone ---
    reg [1:0] was_ns=0, was_ew=0;       // 0 red, 1 yellow, 2 green
    reg [1:0] now_ns, now_ew;
    integer ns_for=0, ew_for=0, both_red_for=0, ns_wait=0, ew_wait=0;
    reg watch=0, was_reset=1;
    always @(posedge clk) #2 begin
        now_ns = ns_green ? 2 : ns_yellow ? 1 : 0;
        now_ew = ew_green ? 2 : ew_yellow ? 1 : 0;
        check(ns_red+ns_yellow+ns_green==1 && ew_red+ew_yellow+ew_green==1, "each approach shows exactly one lamp");
        check(ns_red || ew_red, "one approach is always red");
        if (watch && !was_reset) begin
            if (now_ns!=was_ns) begin
                check(!(was_ns==2 && now_ns==0) && !(was_ns==1 && now_ns==2) && !(was_ns==0 && now_ns==1), "NS lamp order");
                if (was_ns==1) check(ns_for==YELLOW, "NS yellow length");
                if (was_ns==2) check(ns_for>=MIN, "NS minimum green");
                if (now_ns==2) check(both_red_for>=RED, "all red before NS green");
            end
            if (now_ew!=was_ew) begin
                check(!(was_ew==2 && now_ew==0) && !(was_ew==1 && now_ew==2) && !(was_ew==0 && now_ew==1), "EW lamp order");
                if (was_ew==1) check(ew_for==YELLOW, "EW yellow length");
                if (was_ew==2) check(ew_for>=MIN, "EW minimum green");
                if (now_ew==2) check(both_red_for>=RED, "all red before EW green");
            end
        end
        ns_wait = (reset || ns_green) ? 0 : ns_wait+1;
        ew_wait = (reset || ew_green) ? 0 : ew_wait+1;
        if (watch) check(ns_wait<=LONGEST_WAIT && ew_wait<=LONGEST_WAIT, "every approach is served in bounded time");
        ns_for = (now_ns==was_ns) ? ns_for+1 : 1;
        ew_for = (now_ew==was_ew) ? ew_for+1 : 1;
        both_red_for = (now_ns==0 && now_ew==0) ? both_red_for+1 : 0;
        was_ns=now_ns; was_ew=now_ew; was_reset=reset;
    end

    task tick(input integer n); begin repeat(n) @(posedge clk); #3; end endtask
    task wait_phase(input [3:0] target);
        integer timeout;
        begin
            timeout=0;
            while (dut.phase !== target && timeout<200) begin tick(1); timeout=timeout+1; end
            check(timeout<200, "expected phase is reached");
        end
    endtask
    task restart;
        begin watch=0; emergency_ns=0; emergency_ew=0; reset=1; tick(3); reset=0; watch=1; end
    endtask

    integer i, n, seed;
    initial begin
        // --- Sequence shown in docs/img/waveform.png and on the site ---
        tick(3); check(ns_red && ew_red, "all red during reset");
        reset=0; watch=1;
        for (n=0; ns_red && n<50; n=n+1) tick(1);
        check(n==START+RED, "junction clears after reset before the first green");
        check(ns_green && ew_red, "NS green first");
        tick(1); emergency_ew=1;
        wait_phase(1); check(ns_yellow && ew_red, "NS yellow before an EW emergency");
        wait_phase(2); check(ns_red && ew_red, "all red before an EW emergency");
        wait_phase(6); check(ew_green && ns_red, "EW emergency is granted");
        tick(10); check(ew_green, "emergency green is held");
        emergency_ew=0;
        wait_phase(4); check(ew_yellow && ns_red, "EW yellow after the emergency");
        emergency_ns=1;
        wait_phase(5); check(ns_green && ew_red, "NS emergency is granted");
        emergency_ew=1; tick(4);
        check(ns_green && ew_red, "active NS emergency is not interrupted");
        emergency_ns=0;
        wait_phase(6); check(ew_green && ns_red, "waiting EW emergency is served next");
        emergency_ew=0;
        wait_phase(0); check(ns_green, "normal cycle resumes");

        // --- Normal cycle times ---
        restart; wait_phase(0);
        for (n=0; ns_green; n=n+1) tick(1);
        check(n==GREEN, "NS green length");
        wait_phase(3);
        for (n=0; ew_green; n=n+1) tick(1);
        check(n==GREEN, "EW green length");
        wait_phase(0);

        // --- Priority when both ask during all red ---
        restart; tick(1); emergency_ns=1; emergency_ew=1;
        for (n=0; ns_red && ew_red && n<50; n=n+1) tick(1);
        check(ns_green, "NS has priority at a tie");
        // An EW emergency that is already green keeps it.
        restart; wait_phase(3); emergency_ew=1; wait_phase(6); emergency_ns=1; tick(6);
        check(ew_green, "active EW emergency is not interrupted");

        // --- Request already present when its own green starts, for each axis ---
        restart; wait_phase(0); emergency_ns=1;
        repeat (GREEN+5) begin tick(1); check(ns_green, "NS request extends its green"); end
        restart; wait_phase(3); emergency_ew=1;
        repeat (GREEN+5) begin tick(1); check(ew_green, "EW request extends its green"); end

        // --- Stuck requests ---
        restart; emergency_ns=1; wait_phase(5);
        for (n=0; ns_green; n=n+1) tick(1);
        check(n==HOLD+1 && stuck_ns, "stuck NS request is released after the limit");
        emergency_ew=1; wait_phase(6); check(ew_green, "EW emergency is served past a stuck NS request");
        emergency_ew=0; wait_phase(0); wait_phase(3);
        check(stuck_ns, "stuck NS request stays ignored");
        emergency_ns=0; tick(4); check(!stuck_ns, "releasing the input clears the stuck flag");
        emergency_ns=1; wait_phase(5); check(ns_green, "a new request works again");
        restart; emergency_ew=1; wait_phase(6);
        for (n=0; ew_green; n=n+1) tick(1);
        check(n==HOLD+1 && stuck_ew, "stuck EW request is released after the limit");

        // --- Reset from every phase shows all red at once and then clears the junction ---
        for (i=0; i<8; i=i+1) begin
            restart;
            if (i==5) emergency_ns=1;
            if (i==6) emergency_ew=1;
            wait_phase(i);
            watch=0; reset=1; tick(1);
            check(ns_red && ew_red, "reset shows all red");
            reset=0; emergency_ns=0; emergency_ew=0;
            for (n=0; ns_red && ew_red && n<50; n=n+1) tick(1);
            check(n>=START+RED, "junction clears after a reset in any phase");
        end

        // --- Upset registers must fail to red and stay there ---
        for (i=0; i<4; i=i+1) begin
            restart; wait_phase(0); tick(1); watch=0;
            case (i)
                0: begin force dut.ew_lamp=2'd2; end
                1: begin force dut.ns_lamp=2'd3; end
                2: begin force dut.phase=4'd3; end
                3: begin force dut.phase=4'd12; end
            endcase
            #1 check(ns_red && ew_red, "upset register shows all red at once");
            tick(1);
            release dut.ew_lamp; release dut.ns_lamp; release dut.phase;
            tick(40);
            check(lamp_fault && ns_red && ew_red, "lamp fault holds all red until reset");
        end
        restart; check(!lamp_fault, "reset clears a lamp fault");

        // --- Random requests, with the rules above checked on every clock ---
        seed=50;
        for (i=0; i<6000; i=i+1) begin
            if ($random(seed) % 16 == 0) emergency_ns=~emergency_ns;
            if ($random(seed) % 16 == 0) emergency_ew=~emergency_ew;
            if (i % 1500 > 1300) begin emergency_ns=1; emergency_ew=(i % 3000 > 1500); end
            tick(1);
        end

        // --- Long and zero-length settings ---
        restart;
        for (n=0; !long_ew_green && n<80000; n=n+1) @(posedge clk);
        check(n>70000 && n<70100, "a green longer than 16 bits ends");
        n=0; for (i=0; i<200; i=i+1) begin @(posedge clk); #1 n=n+zero_ew_green+zero_ns_green; end
        check(n>60 && n<110, "zero-length settings still cycle");

        $display("PASS: %0d traffic-light checks", checks);
        $finish;
    end
endmodule
