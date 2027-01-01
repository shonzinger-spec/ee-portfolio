`timescale 1ns/1ps
// Short example for the waveform: both masters start together and A loses.
module tb_arbitration;
    reg clk=0, reset=1, start_a=0, start_b=0;
    always #5 clk=~clk;
    tri1 scl_ab, sda_ab;
    wire busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a,busbusy_a;
    wire busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b,busbusy_b;
    i2c_master_tx #(.IDLE_CLOCKS(16'd20)) master_a(clk,reset,start_a,8'ha0,16'd8,busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a,busbusy_a,scl_ab,sda_ab);
    i2c_master_tx #(.IDLE_CLOCKS(16'd20)) master_b(clk,reset,start_b,8'h80,16'd8,busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b,busbusy_b,scl_ab,sda_ab);
    // A slave that acknowledges the ninth clock.
    integer falls=0;
    reg ack_low=0;
    assign sda_ab = ack_low ? 1'b0 : 1'bz;
    always @(negedge scl_ab) if (!reset) begin falls=falls+1; ack_low <= #3 (falls == 9); end
    initial begin
        repeat (4) @(negedge clk); reset=0;
        wait (!busbusy_a && !busbusy_b);
        @(negedge clk); start_a=1; start_b=1;
        wait (busy_a && busy_b); @(negedge clk); start_a=0; start_b=0;
        wait (done_b);
        if (busy_a || !ack_b) $fatal(1, "B should have won and been acknowledged");
        repeat (20) @(negedge clk);
        $display("PASS: A let go and B finished");
        $finish;
    end
    initial begin #100000; $fatal(1, "timeout"); end
endmodule
