`timescale 1ns/1ps
module tb_traffic_light_fsm;
    reg clk=0, reset=1, emergency_ns=0, emergency_ew=0;
    wire ns_red,ns_yellow,ns_green,ew_red,ew_yellow,ew_green;
    integer checks=0;
    traffic_light_fsm #(.NS_GREEN_TICKS(6),.EW_GREEN_TICKS(6),.YELLOW_TICKS(2),.ALL_RED_TICKS(2)) dut(
        clk,reset,emergency_ns,emergency_ew,ns_red,ns_yellow,ns_green,ew_red,ew_yellow,ew_green);
    always #5 clk=~clk;
    always @(posedge clk) if (!reset) begin
        if (ns_green && ew_green) $fatal(1,"conflicting greens asserted");
        if ((ns_yellow || ew_yellow) && (ns_green || ew_green)) $fatal(1,"yellow overlapped a green");
        checks=checks+1;
    end
    task wait_phase;
        input [3:0] target;
        integer timeout;
        begin
            timeout=0;
            while (dut.phase !== target && timeout<100) begin @(posedge clk); timeout=timeout+1; end
            if (timeout>=100) $fatal(1,"timeout waiting for phase %0d, phase=%0d",target,dut.phase);
            #1;
        end
    endtask
    initial begin
        repeat(3) @(posedge clk); reset=0;
        wait_phase(0);
        if (!ns_green || !ew_red) $fatal(1,"bad initial NS green");
        emergency_ew=1;
        wait_phase(1);
        if (!ns_yellow || !ew_red) $fatal(1,"NS yellow safety interval missing");
        wait_phase(2);
        if (!ns_red || !ew_red) $fatal(1,"all-red buffer missing");
        wait_phase(6);
        if (!ew_green || !ns_red) $fatal(1,"EW emergency was not granted");
        emergency_ew=0;
        wait_phase(4);
        if (!ew_yellow || !ns_red) $fatal(1,"EW yellow safety interval missing");
        emergency_ns=1;
        wait_phase(2);
        wait_phase(5);
        if (!ns_green || !ew_red) $fatal(1,"NS emergency was not granted");
        emergency_ew=1;
        repeat(3) @(posedge clk);
        if (!ns_green || ew_green) $fatal(1,"simultaneous emergency request violated priority");
        emergency_ns=0;
        wait_phase(1);
        wait_phase(2);
        wait_phase(6);
        if (!ew_green || ns_green) $fatal(1,"pending EW request was not served safely");
        emergency_ew=0;
        wait_phase(4);
        wait_phase(2);
        wait_phase(0);
        if (!ns_green || !ew_red) $fatal(1,"normal cycle did not resume");
        if (checks<20) $fatal(1,"test did not observe enough synchronous transitions");
        $display("PASS: normal cycle, emergency preemption, yellow/all-red buffers, priority and interlock");
        $finish;
    end
    initial begin #10000; $fatal(1,"traffic FSM test timeout"); end
endmodule
