`timescale 1ns/1ps

module tb_dc_power_telemetry;
    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg resetn = 1'b0;
    reg sample_valid = 1'b0;
    reg [32*16-1:0] va = 0, vb = 0, vc = 0, ia = 0, ib = 0, ic = 0;

    reg [11:0] awaddr = 0;
    reg awvalid = 0;
    wire awready;
    reg [31:0] wdata = 0;
    reg [3:0] wstrb = 0;
    reg wvalid = 0;
    wire wready;
    wire [1:0] bresp;
    wire bvalid;
    reg bready = 0;

    reg [11:0] araddr = 0;
    reg arvalid = 0;
    wire arready;
    wire [31:0] rdata;
    wire [1:0] rresp;
    wire rvalid;
    reg rready = 0;

    dc_power_telemetry #(.MONITORS(32), .WINDOW_LOG2(4)) dut (
        .s_axi_aclk(clk), .s_axi_aresetn(resetn), .sample_valid(sample_valid),
        .va_samples(va), .vb_samples(vb), .vc_samples(vc),
        .ia_samples(ia), .ib_samples(ib), .ic_samples(ic),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready)
    );

    task push_window;
        input signed [15:0] va0;
        input signed [15:0] vb0;
        input signed [15:0] ia1;
        input signed [15:0] ic31;
        integer sample_no;
        begin
            for (sample_no = 0; sample_no < 16; sample_no = sample_no + 1) begin
                @(negedge clk);
                sample_valid = 1'b1;
                va[15:0] = va0;
                vb[15:0] = vb0;
                ia[1*16 +: 16] = ia1;
                ic[31*16 +: 16] = ic31;
                @(posedge clk);
                if ((sample_no % 3) == 0) begin
                    @(negedge clk);
                    sample_valid = 1'b0;
                    @(posedge clk);
                end
            end
            @(negedge clk);
            sample_valid = 1'b0;
            va = 0; vb = 0; ia = 0; ic = 0;
            #1;
        end
    endtask

    task push_non_square_window;
        integer sample_no;
        begin
            for (sample_no = 0; sample_no < 16; sample_no = sample_no + 1) begin
                @(negedge clk);
                sample_valid = 1'b1;
                va[15:0] = sample_no < 8 ? 16'sd3 : 16'sd4;
                @(posedge clk);
            end
            @(negedge clk);
            sample_valid = 1'b0;
            va = 0;
            #1;
        end
    endtask

    task axi_read;
        input [11:0] address;
        output [31:0] value;
        output [1:0] response;
        begin
            @(negedge clk);
            araddr = address;
            arvalid = 1'b1;
            while (!arready) @(negedge clk);
            @(posedge clk);
            #1;
            arvalid = 1'b0;
            wait (rvalid);
            value = rdata;
            response = rresp;
            repeat (2) begin
                @(posedge clk);
                #1;
                if (!rvalid || rdata != value || rresp != response)
                    $fatal(1, "read response changed while RREADY was low");
            end
            @(negedge clk);
            rready = 1'b1;
            @(posedge clk);
            #1;
            rready = 1'b0;
        end
    endtask

    task reject_write_w_before_aw;
        begin
            @(negedge clk);
            wdata = 32'd1;
            wstrb = 4'b0001;
            wvalid = 1'b1;
            while (!wready) @(negedge clk);
            @(posedge clk);
            #1;
            wvalid = 1'b0;
            repeat (2) @(negedge clk);
            awaddr = 12'h00c;
            awvalid = 1'b1;
            while (!awready) @(negedge clk);
            @(posedge clk);
            #1;
            awvalid = 1'b0;
            wait (bvalid);
            if (bresp != 2'b10) $fatal(1, "unsupported write must return DECERR");
            repeat (2) begin
                @(posedge clk);
                #1;
                if (!bvalid || bresp != 2'b10) $fatal(1, "write response changed while BREADY was low");
            end
            @(negedge clk);
            bready = 1'b1;
            @(posedge clk);
            #1;
            bready = 1'b0;
        end
    endtask

    task clear_capture_status_aw_before_w;
        begin
            @(negedge clk);
            awaddr = 12'h008;
            awvalid = 1'b1;
            while (!awready) @(negedge clk);
            @(posedge clk);
            #1;
            awvalid = 1'b0;
            repeat (2) @(negedge clk);
            wdata = 32'd1;
            wstrb = 4'b0001;
            wvalid = 1'b1;
            while (!wready) @(negedge clk);
            @(posedge clk);
            #1;
            wvalid = 1'b0;
            bready = 1'b1;
            wait (bvalid);
            if (bresp != 2'b00) $fatal(1, "control write returned BRESP=%0d", bresp);
            @(posedge clk);
            #1;
            bready = 1'b0;
        end
    endtask

    reg [31:0] value;
    reg [1:0] response;
    initial begin
        repeat (3) @(posedge clk);
        @(negedge clk);
        resetn = 1'b1;

        push_window(16'sd1234, -16'sd2345, 16'sd30000, -16'sd32768);
        axi_read(12'h100, value, response);
        if (response != 2'b00 || value != 1234) $fatal(1, "monitor0 Va RMS expected 1234 got %0d resp %0d", value, response);
        axi_read(12'h104, value, response);
        if (response != 2'b00 || value != 2345) $fatal(1, "monitor0 Vb RMS expected 2345 got %0d resp %0d", value, response);
        axi_read(12'h124, value, response);
        if (response != 2'b00 || value != 30000) $fatal(1, "monitor1 Ia RMS expected 30000 got %0d resp %0d", value, response);
        axi_read(12'h3fc, value, response);
        if (response != 2'b00 || value != 32768) $fatal(1, "monitor31 Ic RMS expected 32768 got %0d resp %0d", value, response);
        axi_read(12'h004, value, response);
        if (response != 2'b00 || value != 1) $fatal(1, "window counter expected 1 got %0d", value);
        axi_read(12'h000, value, response);
        if (response != 2'b00 || value[0] != 1'b1) $fatal(1, "data-valid status was not set");

        clear_capture_status_aw_before_w();
        axi_read(12'h000, value, response);
        if (value[0] != 1'b0) $fatal(1, "independently handshaken control write did not clear status");

        axi_read(12'h400, value, response);
        if (response != 2'b10 || value != 0) $fatal(1, "invalid read must return DECERR/zero");
        reject_write_w_before_aw();

        push_non_square_window();
        axi_read(12'h100, value, response);
        if (response != 2'b00 || value != 3) $fatal(1, "floor(sqrt(mean([3^2,4^2]))) expected 3 got %0d", value);

        push_window(16'sd0, 16'sd0, 16'sd0, 16'sd0);
        axi_read(12'h100, value, response);
        if (response != 2'b00 || value != 0) $fatal(1, "zero-input window should publish zero RMS");
        axi_read(12'h004, value, response);
        if (value != 3) $fatal(1, "window counter expected 3 got %0d", value);

        $display("PASS: 32-monitor RMS windows, signed extremes, channel mapping, AXI-Lite split handshakes, status clear, and invalid address");
        $finish;
    end
endmodule
