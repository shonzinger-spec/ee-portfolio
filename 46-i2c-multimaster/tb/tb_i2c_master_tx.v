`timescale 1ns/1ps
module tb_i2c_master_tx;
    reg clk=0, reset=1;
    always #5 clk=~clk;
    reg start_a=0,start_b=0,start_c=0;
    reg [7:0] data_a=8'ha0,data_b=8'h80,data_c=8'h5a;
    reg [15:0] divider=2;
    tri1 scl_ab,sda_ab,scl_c,sda_c;
    wire busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a;
    wire busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b;
    wire busy_c,done_c,ack_c,lost_c,startseen_c,stopseen_c;
    reg slave_ack_low=0;
    reg stretch_scl_low=0, stretch_done=0;
    integer stretch_ticks=0;
    reg lost_a_seen=0, done_b_seen=0, start_b_seen=0, stop_b_seen=0;
    reg done_c_seen=0, start_c_seen=0, stop_c_seen=0;

    i2c_master_tx master_a(clk,reset,start_a,data_a,divider,busy_a,done_a,ack_a,lost_a,startseen_a,stopseen_a,scl_ab,sda_ab);
    i2c_master_tx master_b(clk,reset,start_b,data_b,divider,busy_b,done_b,ack_b,lost_b,startseen_b,stopseen_b,scl_ab,sda_ab);
    i2c_master_tx master_c(clk,reset,start_c,data_c,divider,busy_c,done_c,ack_c,lost_c,startseen_c,stopseen_c,scl_c,sda_c);
    assign scl_c = stretch_scl_low ? 1'b0 : 1'bz;
    assign sda_c = slave_ack_low ? 1'b0 : 1'bz;

    always @(negedge clk) begin
        slave_ack_low = (master_c.state == 4 || master_c.state == 5);
        if (!stretch_done && master_c.state == 3) begin
            if (stretch_ticks < 4) begin stretch_scl_low=1; stretch_ticks=stretch_ticks+1; end
            else begin stretch_scl_low=0; stretch_done=1; end
        end else if (!stretch_done) stretch_scl_low=0;
    end
    always @(posedge clk) begin
        if (reset) begin lost_a_seen<=0; done_b_seen<=0; start_b_seen<=0; stop_b_seen<=0; done_c_seen<=0; start_c_seen<=0; stop_c_seen<=0; end
        else begin
            if (lost_a) lost_a_seen<=1;
            if (done_b) done_b_seen<=1;
            if (startseen_b) start_b_seen<=1;
            if (stopseen_b) stop_b_seen<=1;
            if (done_c) done_c_seen<=1;
            if (startseen_c) start_c_seen<=1;
            if (stopseen_c) stop_c_seen<=1;
        end
    end

    integer timeout;
    initial begin
        repeat(4) @(posedge clk); reset=0;
        // Simultaneous START; A sends 1 while B sends 0 at bit 5, so A must release and lose.
        @(negedge clk); start_a=1; start_b=1;
        @(negedge clk); start_a=0; start_b=0;
        timeout=0;
        while (!(done_b_seen && lost_a_seen) && timeout<1000) begin @(posedge clk); timeout=timeout+1; end
        if (timeout>=1000) $fatal(1,"multi-master arbitration timed out");
        if (!lost_a_seen || done_a) $fatal(1,"losing master A did not drop arbitration cleanly");
        if (!start_b_seen || !stop_b_seen) $fatal(1,"winner did not observe START and STOP");
        if (ack_b) $fatal(1,"no-slave-ACK bus unexpectedly acknowledged");

        // Separate single-master bus with a modeled slave ACK during the ninth clock.
        @(negedge clk); start_c=1;
        @(negedge clk); start_c=0;
        timeout=0;
        while (!done_c_seen && timeout<1000) begin @(posedge clk); timeout=timeout+1; end
        if (timeout>=1000) $fatal(1,"ACK transfer timed out");
        if (!ack_c || lost_c) $fatal(1,"slave ACK was not sampled");
        if (!stretch_done) $fatal(1,"test did not inject SCL clock stretching");
        if (!start_c_seen || !stop_c_seen) $fatal(1,"single master START/STOP monitor failed");
        if (scl_c !== 1'b1 || sda_c !== 1'b1) $fatal(1,"controller did not release open-drain lines");
        $display("PASS: arbitration loss, winner continuation, ACK/NACK, START/STOP, open-drain release");
        $finish;
    end
    initial begin #20000; $fatal(1,"testbench timeout"); end
endmodule
