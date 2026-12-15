`timescale 1ns/1ps

module tb_link_core;
    reg clk = 0;
    always #5 clk = ~clk;

    reg enc_rst = 1, enc_valid = 0, enc_ctrl = 0;
    reg [7:0] enc_data = 0;
    wire enc_ready, enc_out_valid, enc_err, enc_rd;
    wire [9:0] enc_code;
    encoder_8b10b enc(.clk(clk), .rst(enc_rst), .in_valid(enc_valid), .in_data(enc_data),
        .in_ctrl(enc_ctrl), .in_ready(enc_ready), .out_code(enc_code), .out_valid(enc_out_valid),
        .out_code_err(enc_err), .rd_state(enc_rd));

    reg dec_rst = 1, dec_valid = 0;
    reg [9:0] dec_code = 0;
    wire [7:0] dec_data;
    wire dec_ctrl, dec_out_valid, dec_code_err, dec_disp_err, dec_rd;
    decoder_8b10b dec(.clk(clk), .rst(dec_rst), .in_valid(dec_valid), .in_code(dec_code),
        .out_data(dec_data), .out_ctrl(dec_ctrl), .out_valid(dec_out_valid),
        .out_code_err(dec_code_err), .out_disp_err(dec_disp_err), .rd_state(dec_rd));

    reg bad_rst = 1, bad_valid = 0;
    reg [9:0] bad_code = 0;
    wire [7:0] bad_data;
    wire bad_ctrl, bad_out_valid, bad_code_err, bad_disp_err, bad_rd;
    decoder_8b10b bad_dec(.clk(clk), .rst(bad_rst), .in_valid(bad_valid), .in_code(bad_code),
        .out_data(bad_data), .out_ctrl(bad_ctrl), .out_valid(bad_out_valid),
        .out_code_err(bad_code_err), .out_disp_err(bad_disp_err), .rd_state(bad_rd));

    reg ar_rst = 1, ar_bit_valid = 0, ar_bit = 0;
    wire ar_locked, ar_code_valid, ar_comma;
    wire [9:0] ar_code;
    wire [3:0] ar_offset;
    wire [15:0] ar_frame_errors;
    rx_word_aligner align(.clk(clk), .rst(ar_rst), .bit_valid(ar_bit_valid), .serial_bit(ar_bit),
        .locked(ar_locked), .code_word(ar_code), .code_valid(ar_code_valid), .comma_seen(ar_comma),
        .comma_offset(ar_offset), .framing_error_count(ar_frame_errors));

    reg sr_rst = 1, sr_bit_valid = 0, sr_bit = 0;
    wire sr_locked, sr_comma, sr_byte_valid, sr_byte_ctrl, sr_code_err, sr_disp_err;
    wire [3:0] sr_offset;
    wire [7:0] sr_byte_data;
    wire [15:0] sr_code_errors, sr_disp_errors, sr_frame_errors;
    serial_rx_8b10b serial_rx(.clk(clk), .rst(sr_rst), .bit_valid(sr_bit_valid), .serial_bit(sr_bit),
        .locked(sr_locked), .comma_offset(sr_offset), .comma_pulse(sr_comma), .byte_valid(sr_byte_valid),
        .byte_data(sr_byte_data), .byte_ctrl(sr_byte_ctrl), .code_error(sr_code_err),
        .disparity_error(sr_disp_err), .code_error_count(sr_code_errors),
        .disparity_error_count(sr_disp_errors), .framing_error_count(sr_frame_errors));

    integer tests = 0;
    integer i;

    task reset_codec;
        begin
            @(negedge clk); enc_rst=1; dec_rst=1; enc_valid=0; dec_valid=0;
            @(negedge clk); enc_rst=0; dec_rst=0;
        end
    endtask

    task send_and_check;
        input [7:0] value;
        input control;
        input check_exact;
        input [9:0] exact_code;
        begin
            @(negedge clk); enc_data=value; enc_ctrl=control; enc_valid=1;
            @(posedge clk); #1;
            if (!enc_out_valid || enc_err) $fatal(1, "encoder failed data=%02x K=%b", value, control);
            if (check_exact && enc_code !== exact_code)
                $fatal(1, "wrong encoding %b expected %b", enc_code, exact_code);
            tests = tests + 1;
            @(negedge clk); enc_valid=0; dec_code=enc_code; dec_valid=1;
            @(posedge clk); #1;
            if (!dec_out_valid || dec_code_err || dec_disp_err || dec_data !== value || dec_ctrl !== control)
                $fatal(1, "roundtrip failed code=%b got=%02x K=%b ce=%b de=%b", enc_code, dec_data, dec_ctrl, dec_code_err, dec_disp_err);
            tests = tests + 1;
            @(negedge clk); dec_valid=0;
        end
    endtask

    task send_aligner_bit;
        input b;
        begin
            @(negedge clk); ar_bit_valid=1; ar_bit=b;
            @(posedge clk); #1;
        end
    endtask

    task send_serial_bit;
        input b;
        begin
            @(negedge clk); sr_bit_valid=1; sr_bit=b;
            @(posedge clk); #1;
        end
    endtask

    task test_offset;
        input integer prefix_len;
        integer j;
        begin
            @(negedge clk); ar_rst=1; ar_bit_valid=0;
            @(negedge clk); ar_rst=0;
            for (j=0; j<prefix_len; j=j+1) send_aligner_bit(1'b1);
            if (ar_locked) $fatal(1, "receiver locked before comma at offset %0d", prefix_len);
            for (j=9; j>=0; j=j-1) send_aligner_bit((10'b0011111010 >> j) & 1'b1);
            if (!ar_locked || !ar_comma || !ar_code_valid || ar_code !== 10'b0011111010)
                $fatal(1, "comma lock failed at offset %0d", prefix_len);
            if (ar_offset !== prefix_len[3:0])
                $fatal(1, "wrong comma start offset %0d expected %0d", ar_offset, prefix_len);
            for (j=9; j>=0; j=j-1) send_aligner_bit((10'b0110000100 >> j) & 1'b1);
            if (!ar_code_valid || ar_code !== 10'b0110000100)
                $fatal(1, "aligned word failed at offset %0d got %b", prefix_len, ar_code);
            tests = tests + 2;
        end
    endtask

    initial begin
        repeat (2) @(negedge clk);
        enc_rst=0; dec_rst=0; bad_rst=0; ar_rst=0; sr_rst=0;

        // Exhaustive D.x.y round trips from negative running disparity.
        for (i=0; i<256; i=i+1) send_and_check(i[7:0], 1'b0, 1'b0, 10'b0);

        // K28.5 polarity vectors establish positive RD, followed by exhaustive data at positive RD.
        reset_codec();
        send_and_check(8'hbc, 1'b1, 1'b1, 10'b0011111010);
        send_and_check(8'hbc, 1'b1, 1'b1, 10'b1100000101);
        reset_codec();
        send_and_check(8'hbc, 1'b1, 1'b1, 10'b0011111010);
        for (i=0; i<256; i=i+1) send_and_check(i[7:0], 1'b0, 1'b0, 10'b0);

        // All remaining legal K characters are checked on the current running-disparity sequence.
        for (i=0; i<8; i=i+1) send_and_check((i << 5) | 8'h1c, 1'b1, 1'b0, 10'b0);
        send_and_check(8'hf7, 1'b1, 1'b0, 10'b0);
        send_and_check(8'hfb, 1'b1, 1'b0, 10'b0);
        send_and_check(8'hfd, 1'b1, 1'b0, 10'b0);
        send_and_check(8'hfe, 1'b1, 1'b0, 10'b0);

        // Illegal K request is rejected without changing encoder running disparity.
        @(negedge clk); enc_data=8'h00; enc_ctrl=1; enc_valid=1;
        @(posedge clk); #1;
        if (!enc_err || enc_out_valid) $fatal(1, "illegal K was not rejected");
        tests=tests+1;
        @(negedge clk); enc_valid=0;

        // Opposite-polarity valid code is a disparity error; all-zero is an invalid code.
        @(negedge clk); bad_valid=1; bad_code=10'b1100000101;
        @(posedge clk); #1;
        if (!bad_disp_err || bad_code_err || bad_out_valid) $fatal(1, "disparity error classification failed");
        tests=tests+1;
        @(negedge clk); bad_code=10'b0000000000;
        @(posedge clk); #1;
        if (!bad_code_err || bad_disp_err || bad_out_valid) $fatal(1, "invalid-code classification failed");
        tests=tests+1;

        for (i=0; i<=9; i=i+1) test_offset(i);

        // Full serial path: K28.5 (negative RD), then D.0.0 under positive RD.
        @(negedge clk); sr_rst=1; sr_bit_valid=0;
        @(negedge clk); sr_rst=0;
        for (i=9; i>=0; i=i-1) send_serial_bit((10'b0011111010 >> i) & 1'b1);
        if (!sr_locked || !sr_comma) $fatal(1, "serial receiver failed comma acquisition");
        for (i=9; i>=0; i=i-1) send_serial_bit((10'b0110001011 >> i) & 1'b1);
        @(negedge clk); sr_bit_valid=0;
        @(posedge clk); #1;
        if (!sr_byte_valid || sr_byte_data !== 8'h00 || sr_byte_ctrl || sr_code_err || sr_disp_err)
            $fatal(1, "serial receiver failed decoded payload: valid=%b data=%02x ce=%b de=%b", sr_byte_valid, sr_byte_data, sr_code_err, sr_disp_err);
        $display("RX demo: locked=%0d comma_offset=%0d payload=0x%02x control=%0d", sr_locked, sr_offset, sr_byte_data, sr_byte_ctrl);
        tests=tests+2;

        // A malformed aligned word increments the diagnostic counter; the saturated value must not wrap.
        for (i=9; i>=0; i=i-1) send_serial_bit(1'b0);
        @(negedge clk); sr_bit_valid=0;
        @(posedge clk); #1;
        if (!sr_code_err) $fatal(1, "serial code-error pulse missing");
        @(posedge clk); #1;
        if (sr_code_errors !== 16'd1)
            $fatal(1, "serial code-error metric failed: pulse=%b count=%0d", sr_code_err, sr_code_errors);
        tests=tests+1;
        @(negedge clk); serial_rx.code_error_count=16'hffff;
        for (i=9; i>=0; i=i-1) send_serial_bit(1'b0);
        @(negedge clk); sr_bit_valid=0;
        repeat (2) begin @(posedge clk); #1; end
        if (sr_code_errors !== 16'hffff) $fatal(1, "code-error counter wrapped at saturation");
        tests=tests+1;

        $display("PASS: %0d checks", tests);
        $finish;
    end
endmodule
