// March C- over a zero-wait-state memory port. Sample rdata at a read edge.
module march #(parameter A=5, W=8)(
 input clk, reset, start, input [W-1:0] rdata,
 output reg [A-1:0] addr, output reg [W-1:0] wdata,
 output reg busy, output we, output reg done, fail,
 output reg [A-1:0] first_bad);
 reg [2:0] phase;
 reg writing;
 wire down=phase==3 || phase==4;
 wire terminal=down ? addr==0 : &addr;
 // Expected and written patterns by element:
 // w0, up(r0 w1), up(r1 w0), down(r0 w1), down(r1 w0), r0.
 wire [W-1:0] expected={W{phase==2 || phase==4}};
 assign we=busy && (phase==0 || writing);
 always @* wdata={W{phase==1 || phase==3}};
 always @(posedge clk) begin
  if(reset || (!busy && start)) begin
   busy<=!reset; done<=0; fail<=0; first_bad<=0;
   phase<=0; writing<=0; addr<=0;
  end else if(busy) begin
   if(!we && rdata!=expected) begin
    fail<=1;
    if(!fail) first_bad<=addr;
   end
   if(!we && phase!=5) writing<=1;
   else begin
    writing<=0;
    if(terminal) begin
     if(phase==5) begin done<=1; busy<=0; end
     else begin
      addr<=(phase==2 || phase==3) ? {A{1'b1}} : 0;
      phase<=phase+1;
     end
    end else addr<=down ? addr-1 : addr+1;
   end
  end
 end
endmodule
