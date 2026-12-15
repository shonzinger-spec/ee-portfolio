`timescale 1ns/1ps

module tb_packetizer;
    reg clk=0;
    always #5 clk=~clk;
    reg rst=1, packet_start=0, payload_valid=0, payload_last=0;
    reg [7:0] payload_data=0;
    wire packet_ready, payload_ready, tx_valid, tx_code_err, packet_busy;
    wire [9:0] tx_code;
    integer checks=0;

    tx_packetizer_8b10b dut(.clk(clk), .rst(rst), .packet_start(packet_start),
        .packet_ready(packet_ready), .payload_valid(payload_valid), .payload_ready(payload_ready),
        .payload_data(payload_data), .payload_last(payload_last), .tx_code(tx_code),
        .tx_valid(tx_valid), .tx_code_err(tx_code_err), .packet_busy(packet_busy));

    initial begin
        repeat (2) @(negedge clk);
        rst=0;
        if (!packet_ready || packet_busy) $fatal(1, "packetizer should start idle");
        packet_start=1;
        @(posedge clk); #1;
        if (!tx_valid || tx_code_err || tx_code !== 10'b0011111010 || !packet_busy)
            $fatal(1, "wrong start delimiter: %b", tx_code);
        checks=checks+1;

        @(negedge clk); packet_start=0; payload_valid=1; payload_data=8'h00; payload_last=1;
        @(posedge clk); #1;
        if (!tx_valid || tx_code_err || tx_code !== 10'b0110001011)
            $fatal(1, "wrong payload code: %b", tx_code);
        checks=checks+1;

        @(negedge clk); payload_valid=0; payload_last=0;
        @(posedge clk); #1;
        if (!tx_valid || tx_code_err || tx_code !== 10'b0100010111 || packet_busy)
            $fatal(1, "wrong end delimiter: %b", tx_code);
        checks=checks+1;

        $display("PASS: packetizer %0d checks", checks);
        $finish;
    end
endmodule
