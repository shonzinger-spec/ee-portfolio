`timescale 1ns/1ps
module tb;
 reg clk=0,reset=1,start=0;
 integer fault=0,victim,bitno,seed=107,trial,cycles,t=0;
 reg [7:0] memory[0:31];
 wire [7:0] write_data;
 wire [4:0] addr,first_bad;
 wire busy,we,done,fail;
 march dut(clk,reset,start,memory[addr],addr,write_data,busy,we,done,fail,first_bad);
 always #5 clk=~clk;
 always @(posedge clk) if(busy) begin
  cycles=cycles+1;
  if(trial==3) begin
   $display("%0d,%0d,%0d",t,addr,fail?31:0);
   t=t+1;
  end
  if(we) begin
   memory[addr]<=write_data;
   if(addr==victim) begin
    case(fault)
     1: memory[addr][bitno]<=0; // stuck low
     2: if(write_data[bitno]) memory[addr][bitno]<=memory[addr][bitno];
     3: if(&write_data) memory[victim+1][bitno]<=1;
    endcase
   end
  end
 end
 initial begin
  repeat(2) @(negedge clk);
  reset=0;
  for(trial=0;trial<40;trial=trial+1) begin
   cycles=0; fault=trial%4;
   victim=$unsigned($random(seed))%31;
   bitno=$unsigned($random(seed))%8;
   start=1; @(negedge clk); start=0;
   wait(done); @(negedge clk);
   if(cycles!=320 || fail!==(fault!=0)) $fatal(1,"trial %d",trial);
   if(fault && first_bad!==victim+(fault==3)) $fatal(1,"first mismatch");
  end
  $finish;
 end
 initial #200000 $fatal(1,"timeout");
endmodule
