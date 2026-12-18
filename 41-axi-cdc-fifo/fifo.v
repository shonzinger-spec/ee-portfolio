// AXI4-Stream byte/last subset. Depth = 2^A, A >= 2.
// Assert both resets together and release each synchronously in its own domain.
module fifo #(parameter A=3, W=8)(
 input wclk, wrst, s_valid, s_last, input [W-1:0] s_data,
 output s_ready, almost_full,
 input rclk, rrst, m_ready, output m_valid, m_last,
 output [W-1:0] m_data, output almost_empty);
 localparam D=1<<A;
 reg [W:0] mem[0:D-1];
 reg [W:0] q;
 reg [A:0] wptr,rptr,wgray,rgray;
 (* ASYNC_REG="TRUE" *) reg [A:0] rs1,rs2,ws1,ws2;
 function [A:0] binary;
  input [A:0] gray;
  integer i;
  begin
   binary[A]=gray[A];
   for(i=A-1;i>=0;i=i-1) binary[i]=gray[i]^binary[i+1];
  end
 endfunction
 wire [A:0] used_write=wptr-binary(rs2), used_read=binary(ws2)-rptr;
 assign s_ready=!wrst && used_write<D;
 assign almost_full=used_write>=D-1;
 assign almost_empty=used_read<=1;
 reg valid;
 assign m_valid=valid && !rrst;
 assign {m_last,m_data}=q;
 wire [A:0] wn=wptr+(s_valid && s_ready);
 wire [A:0] rn=rptr+(m_valid && m_ready);
 always @(posedge wclk) begin
  if(wrst) begin rs1<=0; rs2<=0; wptr<=0; wgray<=0; end
  else begin
   rs1<=rgray; rs2<=rs1;
   wptr<=wn; wgray<=wn^(wn>>1);
   if(s_valid && s_ready) mem[wptr[A-1:0]]<={s_last,s_data};
  end
 end
 // Prefetch without retiring the word. Hold q through backpressure.
 always @(posedge rclk) begin
  if(rrst) begin ws1<=0; ws2<=0; rptr<=0; rgray<=0; valid<=0; end
  else begin
   ws1<=wgray; ws2<=ws1;
   rptr<=rn; rgray<=rn^(rn>>1);
   valid<=rn!=binary(ws2);
   if(rn!=binary(ws2)) q<=mem[rn[A-1:0]];
  end
 end
endmodule
