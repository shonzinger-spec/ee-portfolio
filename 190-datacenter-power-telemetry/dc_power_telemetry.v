`timescale 1ns/1ps

// Windowed RMS telemetry for three-phase data-center circuit monitors.
// All samples are signed 16-bit ADC codes and arrive in parallel once per
// sample_valid cycle. RMS outputs are unsigned integer ADC codes.
module dc_power_telemetry #(
    parameter integer MONITORS = 32,
    parameter integer WINDOW_LOG2 = 12
) (
    input  wire                         s_axi_aclk,
    input  wire                         s_axi_aresetn,

    input  wire                         sample_valid,
    input  wire [MONITORS*16-1:0]       va_samples,
    input  wire [MONITORS*16-1:0]       vb_samples,
    input  wire [MONITORS*16-1:0]       vc_samples,
    input  wire [MONITORS*16-1:0]       ia_samples,
    input  wire [MONITORS*16-1:0]       ib_samples,
    input  wire [MONITORS*16-1:0]       ic_samples,

    input  wire [11:0]                  s_axi_awaddr,
    input  wire                         s_axi_awvalid,
    output wire                         s_axi_awready,
    input  wire [31:0]                  s_axi_wdata,
    input  wire [3:0]                   s_axi_wstrb,
    input  wire                         s_axi_wvalid,
    output wire                         s_axi_wready,
    output reg  [1:0]                   s_axi_bresp,
    output reg                          s_axi_bvalid,
    input  wire                         s_axi_bready,

    input  wire [11:0]                  s_axi_araddr,
    input  wire                         s_axi_arvalid,
    output wire                         s_axi_arready,
    output reg  [31:0]                  s_axi_rdata,
    output reg  [1:0]                   s_axi_rresp,
    output reg                          s_axi_rvalid,
    input  wire                         s_axi_rready
);

    localparam integer CHANNELS = MONITORS * 6;
    localparam integer SUM_W = 31 + WINDOW_LOG2;
    localparam integer COUNT_W = WINDOW_LOG2;
    localparam [11:0] STATUS_ADDR = 12'h000;
    localparam [11:0] WINDOWS_ADDR = 12'h004;
    localparam [11:0] CONTROL_ADDR = 12'h008;
    localparam [11:0] RMS_BASE = 12'h100;
    localparam [11:0] RMS_LAST = RMS_BASE + (CHANNELS-1)*4;
    localparam [COUNT_W-1:0] WINDOW_LAST = {COUNT_W{1'b1}};

    reg [COUNT_W-1:0] sample_count;
    reg [31:0] windows_completed;
    reg data_valid;
    reg [SUM_W-1:0] sum_accum [0:CHANNELS-1];
    reg [15:0] rms_value [0:CHANNELS-1];
    wire clear_capture;

    wire signed [15:0] channel_sample [0:CHANNELS-1];
    wire signed [31:0] sample_extended [0:CHANNELS-1];
    wire [31:0] sample_square [0:CHANNELS-1];
    wire [SUM_W-1:0] sum_next [0:CHANNELS-1];

    genvar channel;
    generate
        for (channel = 0; channel < CHANNELS; channel = channel + 1) begin : g_channels
            localparam integer MONITOR_INDEX = channel / 6;
            localparam integer SIGNAL_INDEX = channel % 6;
            if (SIGNAL_INDEX == 0) begin
                assign channel_sample[channel] = va_samples[MONITOR_INDEX*16 +: 16];
            end else if (SIGNAL_INDEX == 1) begin
                assign channel_sample[channel] = vb_samples[MONITOR_INDEX*16 +: 16];
            end else if (SIGNAL_INDEX == 2) begin
                assign channel_sample[channel] = vc_samples[MONITOR_INDEX*16 +: 16];
            end else if (SIGNAL_INDEX == 3) begin
                assign channel_sample[channel] = ia_samples[MONITOR_INDEX*16 +: 16];
            end else if (SIGNAL_INDEX == 4) begin
                assign channel_sample[channel] = ib_samples[MONITOR_INDEX*16 +: 16];
            end else begin
                assign channel_sample[channel] = ic_samples[MONITOR_INDEX*16 +: 16];
            end
            assign sample_extended[channel] = {{16{channel_sample[channel][15]}}, channel_sample[channel]};
            assign sample_square[channel] = sample_extended[channel] * sample_extended[channel];
            assign sum_next[channel] = sum_accum[channel] + {{(SUM_W-32){1'b0}}, sample_square[channel]};
        end
    endgenerate

    // Restoring base-4 integer square root. The largest mean square is
    // 2^30 (the square of -32768), so 16 digit-pairs return the full result.
    function [15:0] integer_sqrt;
        input [30:0] radicand;
        integer digit;
        reg [31:0] remainder_work;
        reg [31:0] root_work;
        reg [31:0] trial_work;
        reg [1:0] pair_work;
        begin
            remainder_work = 0;
            root_work = 0;
            trial_work = 0;
            pair_work = 0;
            for (digit = 15; digit >= 0; digit = digit - 1) begin
                pair_work = (radicand >> (digit * 2)) & 2'b11;
                remainder_work = (remainder_work << 2) | pair_work;
                trial_work = (root_work << 2) | 1;
                if (remainder_work >= trial_work) begin
                    remainder_work = remainder_work - trial_work;
                    root_work = (root_work << 1) | 1;
                end else begin
                    root_work = root_work << 1;
                end
            end
            integer_sqrt = root_work[15:0];
        end
    endfunction

    integer reset_index;
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            sample_count <= {COUNT_W{1'b0}};
            windows_completed <= 32'd0;
            data_valid <= 1'b0;
            for (reset_index = 0; reset_index < CHANNELS; reset_index = reset_index + 1) begin
                sum_accum[reset_index] <= {SUM_W{1'b0}};
                rms_value[reset_index] <= 16'd0;
            end
        end else begin
            if (clear_capture) data_valid <= 1'b0;
            if (sample_valid) begin
                if (sample_count == WINDOW_LAST) begin
                    sample_count <= {COUNT_W{1'b0}};
                    windows_completed <= windows_completed + 1'b1;
                    data_valid <= 1'b1;
                    for (reset_index = 0; reset_index < CHANNELS; reset_index = reset_index + 1) begin
                        rms_value[reset_index] <= integer_sqrt(sum_next[reset_index] >> WINDOW_LOG2);
                        sum_accum[reset_index] <= {SUM_W{1'b0}};
                    end
                end else begin
                    sample_count <= sample_count + 1'b1;
                    for (reset_index = 0; reset_index < CHANNELS; reset_index = reset_index + 1)
                        sum_accum[reset_index] <= sum_next[reset_index];
                end
            end
        end
    end

    reg aw_pending;
    reg w_pending;
    reg [11:0] awaddr_hold;
    reg [31:0] wdata_hold;
    reg [3:0] wstrb_hold;
    wire aw_fire = s_axi_awvalid && s_axi_awready;
    wire w_fire = s_axi_wvalid && s_axi_wready;
    wire [11:0] write_address = aw_pending ? awaddr_hold : s_axi_awaddr;
    wire [31:0] write_data = w_pending ? wdata_hold : s_axi_wdata;
    wire [3:0] write_strobe = w_pending ? wstrb_hold : s_axi_wstrb;
    wire write_commit = !s_axi_bvalid && (aw_pending || aw_fire) && (w_pending || w_fire);
    assign clear_capture = write_commit && (write_address == CONTROL_ADDR) && write_strobe[0] && write_data[0];
    assign s_axi_awready = !aw_pending && !s_axi_bvalid;
    assign s_axi_wready = !w_pending && !s_axi_bvalid;

    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            aw_pending <= 1'b0;
            w_pending <= 1'b0;
            awaddr_hold <= 12'd0;
            wdata_hold <= 32'd0;
            wstrb_hold <= 4'd0;
            s_axi_bvalid <= 1'b0;
            s_axi_bresp <= 2'b00;
        end else begin
            if (aw_fire) begin
                aw_pending <= 1'b1;
                awaddr_hold <= s_axi_awaddr;
            end
            if (w_fire) begin
                w_pending <= 1'b1;
                wdata_hold <= s_axi_wdata;
                wstrb_hold <= s_axi_wstrb;
            end
            if (write_commit) begin
                aw_pending <= 1'b0;
                w_pending <= 1'b0;
                s_axi_bvalid <= 1'b1;
                if (write_address == CONTROL_ADDR && write_strobe[0]) begin
                    s_axi_bresp <= 2'b00;
                end else begin
                    s_axi_bresp <= 2'b10;
                end
            end
            if (s_axi_bvalid && s_axi_bready) s_axi_bvalid <= 1'b0;
        end
    end

    reg [31:0] read_data_comb;
    reg [1:0] read_resp_comb;
    integer read_index;
    always @* begin
        read_data_comb = 32'd0;
        read_resp_comb = 2'b10;
        read_index = 0;
        if (s_axi_araddr[1:0] == 2'b00) begin
            if (s_axi_araddr == STATUS_ADDR) begin
                read_data_comb = {31'd0, data_valid};
                read_resp_comb = 2'b00;
            end else if (s_axi_araddr == WINDOWS_ADDR) begin
                read_data_comb = windows_completed;
                read_resp_comb = 2'b00;
            end else if (s_axi_araddr >= RMS_BASE && s_axi_araddr <= RMS_LAST) begin
                read_index = (s_axi_araddr - RMS_BASE) >> 2;
                read_data_comb = {16'd0, rms_value[read_index]};
                read_resp_comb = 2'b00;
            end
        end
    end

    assign s_axi_arready = !s_axi_rvalid;
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            s_axi_rdata <= 32'd0;
            s_axi_rresp <= 2'b00;
            s_axi_rvalid <= 1'b0;
        end else begin
            if (s_axi_arvalid && s_axi_arready) begin
                s_axi_rdata <= read_data_comb;
                s_axi_rresp <= read_resp_comb;
                s_axi_rvalid <= 1'b1;
            end
            if (s_axi_rvalid && s_axi_rready) s_axi_rvalid <= 1'b0;
        end
    end

    initial begin
        if (MONITORS < 1) $error("MONITORS must be at least one");
        if (WINDOW_LOG2 < 1 || WINDOW_LOG2 > 16) $error("WINDOW_LOG2 must be in [1,16]");
        if (RMS_LAST > 12'hFFC) $error("RMS address map exceeds the 12-bit AXI-Lite aperture");
    end

endmodule
