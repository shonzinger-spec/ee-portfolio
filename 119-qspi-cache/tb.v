`timescale 1ns/1ps
module tb;
 reg clk=0, reset=1, req=0;
 reg [23:0] address;
 reg [31:0] shift;
 integer bitcount=0,transactions=0,i,latency,total=0;
 wire ready,cs,sck,mosi,drive;
 wire [31:0] data;
 wire [7:0] octet=(shift[7:0]+((bitcount-40)/2)) ^ 8'ha5;
 wire [3:0] dq=bitcount%2==0 ? octet[7:4] : octet[3:0];
 qspi dut(clk,reset,req,address,ready,data,cs,sck,mosi,drive,dq);
 always #5 clk=~clk;
 always @(negedge cs) begin bitcount=0; transactions=transactions+1; end
 always @(posedge sck) if(!cs) begin
  if(drive!==(bitcount<32)) $fatal(1,"turnaround");
  if(bitcount<32) shift<={shift[30:0],mosi};
  if(bitcount==32 && shift!=={8'h6b,address[23:4],4'b0}) $fatal(1,"command");
  bitcount<=bitcount+1;
 end
 function [7:0] flash;
  input [23:0] a;
  begin flash=a[7:0]^8'ha5; end
 endfunction
 initial begin
  repeat(3) @(negedge clk);
  reset=0;
  for(i=0;i<33;i=i+1) begin
   address=(i==32)?24'h120000:24'h120000+i*4;
   req=1; latency=0;
   do begin @(negedge clk); latency=latency+1; end while(!ready);
   if(data!=={flash(address),flash(address+1),flash(address+2),flash(address+3)})
    $fatal(1,"payload");
   if(latency!=(i%4==0?145:1)) $fatal(1,"latency");
   total=total+latency;
   $display("%0d,%0d,%0d",i,latency,total/(i+1));
   req=0; @(negedge clk);
  end
  if(transactions!=9) $fatal(1,"miss count");
  $finish;
 end
 initial #50000 $fatal(1,"timeout");
endmodule
