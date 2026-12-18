// Read-only memory bus. Hold request and byte address until ready.
// Flash interface: 0x6b, 24-bit address, eight dummy clocks, quad data.
module qspi(input clk, reset, req, input [23:0] address,
 output reg ready, output reg [31:0] data, output reg cs_n, sck,
 output mosi, output drive, input [3:0] dq);
 reg [31:0] cmd;
 reg [6:0] count;
 reg [23:0] pending;
 reg [19:0] tag;
 reg [127:0] cache;
 reg cached;
 assign drive=!cs_n && count<32;
 assign mosi=cmd[31];
 function [31:0] word;
  input [127:0] line;
  input [1:0] offset;
  begin word=line[127-offset*32 -:32]; end
 endfunction
 always @(posedge clk) begin
  if(reset) begin
   cs_n<=1; ready<=0; sck<=0; cached<=0; count<=0;
  end else begin
   ready<=0;
   if(cs_n) begin
    if(req && !ready) begin
     if(cached && tag==address[23:4]) begin
      ready<=1; data<=word(cache,address[3:2]);
     end else begin
      pending<=address; cmd<={8'h6b,address[23:4],4'b0};
      cs_n<=0; count<=0; cached<=0;
     end
    end
   end else begin
    sck<=~sck;
    if(!sck) begin
     if(count>=40) cache<={cache[123:0],dq};
    end else begin
     if(count<32) cmd<={cmd[30:0],1'b0};
     if(count==71) begin
      cached<=1; tag<=pending[23:4]; cs_n<=1;
      data<=word(cache,pending[3:2]); ready<=1;
     end else count<=count+1;
    end
   end
  end
 end
endmodule
