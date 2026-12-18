`timescale 1ns/1ps
module tb;
 reg w=0,r=0,rst=1,ready=0;
 integer sent=0,received=0,t=0,full=0;
 wire accept,nearfull,nearempty,valid,last;
 wire [7:0] data;
 fifo dut(w,rst,sent<128,sent%7==6,sent[7:0],accept,nearfull,
          r,rst,ready,valid,last,data,nearempty);
 always #3 w=~w;
 always #5 r=~r;
 initial begin #22 rst=0; #5000 $fatal(1,"timeout"); end
 always @(posedge w) if(!rst) begin
  if(sent<128 && accept) sent<=sent+1;
  if(!accept) begin
   full<=1;
   if(nearfull!==1) $fatal(1,"missing near-full");
  end
 end
 reg held=0;
 reg [8:0] old;
 always @(posedge r) if(!rst) begin
  t<=t+1;
  ready<=t>=10 && (t%5!=2) && (t%11!=1);
  if(held && (!valid || {last,data}!==old)) $fatal(1,"stall");
  old<={last,data}; held<=valid && !ready;
  if(valid && ready) begin
   if(data!==received[7:0] || last!==(received%7==6)) $fatal(1,"order");
   received<=received+1;
  end
  if(sent-received>8 || sent<received) $fatal(1,"capacity");
  $display("%0d,%0d,%0d",$time,sent-received,dut.used_read);
  if(received==128) begin
   if(!full || !nearempty || valid || sent!=128) $fatal(1,"drain");
   $finish;
  end
 end
endmodule
